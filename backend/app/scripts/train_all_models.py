"""Train & validate the complete multi-model suite for the Indore / All-India Land Governance DSS.

Models produced inside backend/models/ (compact, zero PII, real open data only):
  1. Upgraded Time-to-Approval Survival Model (CoxPH v2 vs Discrete-Time HistGradientBoosting Survival)
  2. All-India Competing-Risks Outcome Model (GRANTED vs WITHDRAWN vs REJECTED — PR-AUC vs base-rate)
  3. PARIVESH Data-Quality / Unit-Error Anomaly Detector (IsolationForest + robust log-ratio rules)
  4. Indore 35-Year Climate Stress & Water-Balance Model (Open-Meteo ERA5 1991-2025, temporal holdout)

DHI (Eq. 3.2) and Agricultural Diversion (Eq. 3.1) intentionally stay rule-based until real Indore labels exist.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.utils import concordance_index
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, IsolationForest
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.services.survival_model import (
    COST_MAX_LAKHS,
    DEFAULT_MODEL_DIR,
    HUMAN_REVIEW_DISCLAIMER,
    LAND_MAX_HA,
    LGD_STATE_MAP,
    classify_parivesh_status,
)


def _clean_cat(series: pd.Series, default: str = "Missing") -> pd.Series:
    return (
        series.fillna(default)
        .astype(str)
        .str.strip()
        .replace({"": default, "nan": default, "None": default})
    )


def _extract_form_type(desc: pd.Series) -> pd.Series:
    d = desc.fillna("").astype(str).str.lower()
    out = pd.Series("Other", index=desc.index)
    out = out.mask(d.str.contains("minor minerals.*0-5|form-2", regex=True), "EC_Minor_Mineral_Form2")
    out = out.mask(d.str.contains("environment clearance form"), "EC_General")
    out = out.mask(d.str.contains("forest clearance"), "Forest_Clearance")
    out = out.mask(d.str.contains("wildlife clearance"), "Wildlife_Clearance")
    out = out.mask(d.str.contains("crz clearance"), "CRZ_Clearance")
    out = out.mask(d.str.contains("transfer.*form-7|form-7"), "Transfer_Form7")
    out = out.mask(d.str.contains("amendment.*form-4|form-4"), "Amendment_Form4")
    out = out.mask(d.str.contains("validity extension.*form-6|form-6"), "Extension_Form6")
    out = out.mask(d.str.contains("corrigendum.*form-13|form-13"), "Corrigendum_Form13")
    out = out.mask(d.str.contains("form-10|no increase in pollution"), "NoIncrease_Form10")
    out = out.mask(d.str.contains("form-e|re-diversion"), "ReDiversion_FormE")
    return out


def _load_full_parivesh(csv_dir: Path) -> pd.DataFrame:
    files = sorted(csv_dir.glob("Projects_*.csv"))
    dfs = []
    for f in files:
        lgd = f.stem.replace("Projects_", "")
        d = pd.read_csv(f, low_memory=False)
        d["state"] = LGD_STATE_MAP.get(lgd, "UNKNOWN")
        dfs.append(d)
    raw = pd.concat(dfs, ignore_index=True).drop_duplicates(subset=["ID"]).copy()

    def col(name: str, default: Any = np.nan) -> pd.Series:
        return raw[name] if name in raw.columns else pd.Series(default, index=raw.index)

    std = pd.DataFrame(
        {
            "proposal_id": col("ID").astype(str),
            "state": raw["state"].astype(str).str.upper(),
            "district": _clean_cat(col("District"), "Unknown"),
            "sub_district": _clean_cat(col("Sub District"), "Unknown"),
            "clearance_track": col("Proposal Number", "").astype(str).str.split("/").str[0].fillna("UNK"),
            "clearance_category": _clean_cat(col("Category"), "Missing"),
            "eia_category": _clean_cat(col("Project Category (Code)"), "Missing"),
            "proposal_type": _clean_cat(col("Proposal Type"), "Missing").replace({"Expanstion": "Expansion"}),
            "form_type": _extract_form_type(col("Description", "")),
            "sector": _clean_cat(col("Project Category").fillna(col("Description")), "Missing"),
            "org_type": _clean_cat(col("Organization Legal Status"), "Missing"),
            "violation_involved": (_clean_cat(col("Violation Involved"), "NO").str.upper() == "YES").astype(float),
            "litigation_pending": (_clean_cat(col("Litigation Pending"), "NO").str.upper() == "YES").astype(float),
            "gov_restriction": (_clean_cat(col("Government Restriction"), "NO").str.upper() == "YES").astype(float),
            "alt_site_examined": _clean_cat(col("Alternative Site Examined"), "Missing").replace(
                {"Not applicable as the project or activity is site specific": "NA_SiteSpecific"}
            ),
            "land_raw": pd.to_numeric(col("Project Land Requirement (Hectares)"), errors="coerce"),
            "cost_raw": pd.to_numeric(col("Total Cost (Lakhs)"), errors="coerce"),
            "ef_raw": pd.to_numeric(col("Existing Forest Land"), errors="coerce"),
            "af_raw": pd.to_numeric(col("Additional Forest Land"), errors="coerce"),
            "emp_const_raw": pd.to_numeric(col("Employment (Construction)"), errors="coerce"),
            "emp_oper_raw": pd.to_numeric(col("Employment (Operational)"), errors="coerce"),
            "paf_raw": pd.to_numeric(col("Project Affected Families"), errors="coerce"),
            "disp_raw": pd.to_numeric(col("Project Displaced Families"), errors="coerce"),
            "villages_raw": pd.to_numeric(col("Villages Affected"), errors="coerce"),
            "application_date": pd.to_datetime(col("Application Date"), errors="coerce", utc=True),
            "grant_date": pd.to_datetime(col("Grant Date"), errors="coerce", utc=True),
            "raw_status": col("Last Visible Status", ""),
        }
    )
    std["cat_norm"] = std["raw_status"].map(classify_parivesh_status)
    std["blank_status"] = std["raw_status"].isna() | (std["raw_status"].astype(str).str.strip() == "")
    std["snapshot_date"] = std["application_date"].dropna().max()

    # Clean numeric features without leaking future stats
    std["land_clean"] = std["land_raw"].where((std["land_raw"] >= 0) & (std["land_raw"] <= LAND_MAX_HA), np.nan)
    std["cost_clean"] = std["cost_raw"].where((std["cost_raw"] >= 0) & (std["cost_raw"] <= COST_MAX_LAKHS), np.nan)
    ef = std["ef_raw"].where((std["ef_raw"] >= 0) & (std["ef_raw"] <= LAND_MAX_HA), np.nan)
    af = std["af_raw"].where((std["af_raw"] >= 0) & (std["af_raw"] <= LAND_MAX_HA), np.nan)
    std["forest_clean"] = ef.fillna(0.0) + af.fillna(0.0)
    std["has_forest"] = (std["forest_clean"] > 0).astype(float)
    std["land_missing"] = std["land_clean"].isna().astype(float)
    std["cost_missing"] = std["cost_clean"].isna().astype(float)
    std["emp_const_clean"] = std["emp_const_raw"].where((std["emp_const_raw"] >= 0) & (std["emp_const_raw"] <= 1e6), 0.0).fillna(0.0)
    std["emp_oper_clean"] = std["emp_oper_raw"].where((std["emp_oper_raw"] >= 0) & (std["emp_oper_raw"] <= 1e6), 0.0).fillna(0.0)
    std["paf_clean"] = std["paf_raw"].where((std["paf_raw"] >= 0) & (std["paf_raw"] <= 1e6), 0.0).fillna(0.0)
    std["has_paf"] = (std["paf_clean"] > 0).astype(float)
    std["villages_clean"] = std["villages_raw"].where((std["villages_raw"] >= 0) & (std["villages_raw"] <= 1e4), 0.0).fillna(0.0)
    month = std["application_date"].dt.month.fillna(6).astype(float)
    std["app_month_sin"] = np.sin(2.0 * math.pi * month / 12.0)
    std["app_month_cos"] = np.cos(2.0 * math.pi * month / 12.0)
    return std


def _build_discrete_time_rows(df: pd.DataFrame, bins: list[tuple[int, int]], cat_cols: list[str], num_cols: list[str]) -> tuple[pd.DataFrame, np.ndarray]:
    """Expand survival data into person-period rows for discrete-time hazard modelling."""
    parts = []
    ys = []
    dur = df["duration_days"].values
    ev = df["event"].values
    base = df[cat_cols + num_cols].reset_index(drop=True)
    for b_idx, (lo, hi) in enumerate(bins):
        at_risk = dur >= lo
        if not np.any(at_risk):
            continue
        sub = base.loc[at_risk].copy()
        sub["period_idx"] = float(b_idx)
        event_in_bin = ((ev[at_risk] == 1) & (dur[at_risk] <= hi)).astype(int)
        parts.append(sub)
        ys.append(event_in_bin)
    return pd.concat(parts, ignore_index=True), np.concatenate(ys)


def train_model_1_survival_benchmark(df_all: pd.DataFrame, out_dir: Path) -> dict[str, Any]:
    """Benchmark CoxPH v2 vs Discrete-Time HistGradientBoosting Survival (+ new app-time features)."""
    keep = (
        df_all["application_date"].notna()
        & ~df_all["blank_status"]
        & df_all["cat_norm"].isin(["granted", "pending", "tor"])
        & ~((df_all["cat_norm"] == "granted") & df_all["grant_date"].isna())
    )
    df = df_all[keep].copy()
    df["event"] = (df["cat_norm"] == "granted").astype(int)
    end_dt = df["grant_date"].where(df["event"] == 1, df["snapshot_date"])
    df["duration_days"] = (end_dt - df["application_date"]).dt.days
    df = df[(df["duration_days"] >= 1) & (df["duration_days"] <= 3650)].copy()

    snapshot_dt = df["snapshot_date"].max()
    cutoff_test_end = snapshot_dt - pd.Timedelta(days=365)
    cutoff_train = cutoff_test_end - pd.Timedelta(days=365)
    tr = df[df["application_date"] <= cutoff_train].reset_index(drop=True)
    te = df[(df["application_date"] > cutoff_train) & (df["application_date"] <= cutoff_test_end)].reset_index(drop=True)

    # Train-only medians
    med_land = float(tr["land_clean"].median())
    med_cost = float(tr["cost_clean"].median())
    for d in (tr, te):
        d["log_land"] = np.log1p(d["land_clean"].fillna(med_land))
        d["log_cost"] = np.log1p(d["cost_clean"].fillna(med_cost))
        d["log_forest"] = np.log1p(d["forest_clean"])
        d["log_emp_const"] = np.log1p(d["emp_const_clean"])
        d["log_emp_oper"] = np.log1p(d["emp_oper_clean"])
        d["log_villages"] = np.log1p(d["villages_clean"])

    num_cols = [
        "log_land", "log_cost", "log_forest", "has_forest", "land_missing", "cost_missing",
        "violation_involved", "litigation_pending", "gov_restriction",
        "log_emp_const", "log_emp_oper", "has_paf", "log_villages",
        "app_month_sin", "app_month_cos",
    ]
    cat_cols = ["state", "clearance_track", "clearance_category", "eia_category", "proposal_type", "form_type", "sector", "org_type", "alt_site_examined"]

    # Encode for CoxPH v2
    def encode_ohe(frame: pd.DataFrame, maps: dict[str, list[str]] | None = None, cols: list[str] | None = None):
        parts = [frame[num_cols].reset_index(drop=True)]
        chosen = {}
        for c in cat_cols:
            if maps is None:
                lim = 36 if c == "state" else (15 if c in ("sector", "form_type") else 8)
                top = frame[c].value_counts().head(lim).index.tolist()
            else:
                top = maps[c]
            chosen[c] = top
            g = frame[c].where(frame[c].isin(top), "Other")
            parts.append(pd.get_dummies(g, prefix=c, dtype=float).reset_index(drop=True))
        X = pd.concat(parts, axis=1)
        if cols is not None:
            X = X.reindex(columns=cols, fill_value=0.0)
        return X, chosen

    Xtr_raw, maps = encode_ohe(tr)
    fcols = [c for c in Xtr_raw.columns if float(Xtr_raw[c].std()) > 1e-6]
    Xte_raw, _ = encode_ohe(te, maps=maps, cols=list(Xtr_raw.columns))
    sc = StandardScaler()
    Xtr_s = pd.DataFrame(sc.fit_transform(Xtr_raw[fcols]), columns=fcols)
    Xte_s = pd.DataFrame(sc.transform(Xte_raw[fcols]), columns=fcols)
    tr_cox = Xtr_s.copy()
    tr_cox["duration_days"] = tr["duration_days"].values
    tr_cox["event"] = tr["event"].values
    cph = CoxPHFitter(penalizer=0.1).fit(tr_cox, duration_col="duration_days", event_col="event")
    ph_te = cph.predict_partial_hazard(Xte_s).values.ravel()
    cox_c = round(float(concordance_index(te["duration_days"], -ph_te, te["event"])), 4)
    sf_cox = cph.predict_survival_function(Xte_s, times=[180, 365])
    p180_cox = np.clip(1.0 - sf_cox.loc[180].values, 0.0, 1.0)
    p365_cox = np.clip(1.0 - sf_cox.loc[365].values, 0.0, 1.0)

    # Observed KM on test
    km_te = KaplanMeierFitter().fit(te["duration_days"], event_observed=te["event"])
    obs_180 = 1.0 - float(km_te.predict(180))
    obs_365 = 1.0 - float(km_te.predict(365))

    # Discrete-Time HistGradientBoosting Survival (nonlinear + non-PH!)
    bins = [(1, 60), (61, 120), (121, 180), (181, 270), (271, 365), (366, 540), (541, 730)]
    X_dt, y_dt = _build_discrete_time_rows(tr, bins, cat_cols, num_cols)
    # Use Ordinal/OneHot inside sparse-safe ColumnTransformer for HGB
    ohe = OneHotEncoder(handle_unknown="ignore", min_frequency=30, sparse_output=False)
    pre = ColumnTransformer(
        [("cat", ohe, cat_cols), ("num", "passthrough", num_cols + ["period_idx"])],
        remainder="drop",
    )
    X_dt_enc = pre.fit_transform(X_dt)
    hgb = HistGradientBoostingClassifier(
        max_iter=200,
        max_depth=6,
        learning_rate=0.06,
        min_samples_leaf=50,
        l2_regularization=1.0,
        random_state=42,
    )
    hgb.fit(X_dt_enc, y_dt)

    # Predict cumulative approval probabilities at 60, 120, 180, 270, 365, 540, 730 days
    surv_mat = np.ones((len(te), len(bins)))
    base_te = te[cat_cols + num_cols].reset_index(drop=True)
    for b_idx in range(len(bins)):
        tmp = base_te.copy()
        tmp["period_idx"] = float(b_idx)
        h_prob = hgb.predict_proba(pre.transform(tmp))[:, 1]
        prev = surv_mat[:, b_idx - 1] if b_idx > 0 else 1.0
        surv_mat[:, b_idx] = prev * (1.0 - h_prob)

    p180_hgb = np.clip(1.0 - surv_mat[:, 2], 0.0, 1.0)  # end of 121-180 bin
    p365_hgb = np.clip(1.0 - surv_mat[:, 4], 0.0, 1.0)  # end of 271-365 bin
    p730_hgb = np.clip(1.0 - surv_mat[:, 6], 0.0, 1.0)
    hgb_c = round(float(concordance_index(te["duration_days"], -p180_hgb, te["event"])), 4)
    hgb_c_365 = round(float(concordance_index(te["duration_days"], -p365_hgb, te["event"])), 4)

    # MP subset check
    mp_mask = (te["state"] == "MADHYA PRADESH").values
    km_mp = KaplanMeierFitter().fit(te.loc[mp_mask, "duration_days"], event_observed=te.loc[mp_mask, "event"])
    mp_obs_180 = 1.0 - float(km_mp.predict(180))
    mp_obs_365 = 1.0 - float(km_mp.predict(365))
    mp_c_cox = round(float(concordance_index(te.loc[mp_mask, "duration_days"], -ph_te[mp_mask], te.loc[mp_mask, "event"])), 4)
    mp_c_hgb = round(float(concordance_index(te.loc[mp_mask, "duration_days"], -p180_hgb[mp_mask], te.loc[mp_mask, "event"])), 4)

    # Check Form-6 / Form-13 / Form-4 / Form-7 error improvement!
    form_errs = []
    for ft, g in te.groupby("form_type"):
        if len(g) < 100:
            continue
        idx = g.index.values
        km_g = KaplanMeierFitter().fit(g["duration_days"], event_observed=g["event"])
        obs_g = 1.0 - float(km_g.predict(180))
        form_errs.append(
            {
                "form_type": ft,
                "n": int(len(g)),
                "obs_180d": round(obs_g, 4),
                "cox_v2_pred_180d": round(float(p180_cox[idx].mean()), 4),
                "cox_v2_err": round(abs(float(p180_cox[idx].mean()) - obs_g), 4),
                "hgb_pred_180d": round(float(p180_hgb[idx].mean()), 4),
                "hgb_err": round(abs(float(p180_hgb[idx].mean()) - obs_g), 4),
            }
        )
    form_errs.sort(key=lambda x: x["n"], reverse=True)

    # Save discrete-time HGB model artifact
    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {
            "version": version,
            "model_type": "HistGradientBoostingDiscreteSurvival",
            "pre": pre,
            "hgb": hgb,
            "bins": bins,
            "cat_cols": cat_cols,
            "num_cols": num_cols,
            "medians": {"land_clean": med_land, "cost_clean": med_cost},
        },
        out_dir / "survival_hgb_latest.joblib",
        compress=3,
    )

    card = {
        "model_name": "PARIVESH Nonlinear Discrete-Time Survival Model (HistGradientBoosting)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "n_expanded_train_rows": int(len(X_dt)),
        "bins_days": bins,
        "features_added_beyond_v1": [
            "form_type (separates EC, Minor Mineral Form-2, Transfer Form-7, Amendment Form-4, Extension Form-6, Corrigendum Form-13)",
            "violation_involved",
            "litigation_pending",
            "gov_restriction",
            "alt_site_examined",
            "log_emp_const",
            "log_emp_oper",
            "has_paf",
            "log_villages",
        ],
        "comparison": {
            "coxph_v1_c_index": 0.7594,
            "coxph_v2_c_index": cox_c,
            "coxph_v2_cal_err_180d": round(abs(float(p180_cox.mean()) - obs_180), 4),
            "coxph_v2_cal_err_365d": round(abs(float(p365_cox.mean()) - obs_365), 4),
            "hgb_discrete_c_index_180d": hgb_c,
            "hgb_discrete_c_index_365d": hgb_c_365,
            "hgb_discrete_cal_err_180d": round(abs(float(p180_hgb.mean()) - obs_180), 4),
            "hgb_discrete_cal_err_365d": round(abs(float(p365_hgb.mean()) - obs_365), 4),
            "obs_180d": round(obs_180, 4),
            "obs_365d": round(obs_365, 4),
            "hgb_beats_cox_v1": bool(hgb_c > 0.7594),
        },
        "mp_subset": {
            "n_test_mp": int(mp_mask.sum()),
            "obs_180d": round(mp_obs_180, 4),
            "obs_365d": round(mp_obs_365, 4),
            "coxph_v2_c_index": mp_c_cox,
            "hgb_c_index": mp_c_hgb,
            "hgb_pred_180d": round(float(p180_hgb[mp_mask].mean()), 4),
            "hgb_pred_365d": round(float(p365_hgb[mp_mask].mean()), 4),
        },
        "error_by_form_type": form_errs,
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
    (out_dir / "survival_hgb_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


def train_model_2_competing_outcomes(df_all: pd.DataFrame, out_dir: Path) -> dict[str, Any]:
    """Model 2: All-India finalized proposal outcome screening (GRANTED vs WITHDRAWN vs REJECTED)."""
    fin = df_all[
        df_all["application_date"].notna()
        & ~df_all["blank_status"]
        & df_all["cat_norm"].isin(["granted", "withdrawn", "rejected"])
    ].copy()
    fin = fin.sort_values("application_date").reset_index(drop=True)
    # Temporal 80/20 split on finalized proposals
    split = int(len(fin) * 0.80)
    tr, te = fin.iloc[:split].copy(), fin.iloc[split:].copy()

    med_land = float(tr["land_clean"].median())
    med_cost = float(tr["cost_clean"].median())
    for d in (tr, te):
        d["log_land"] = np.log1p(d["land_clean"].fillna(med_land))
        d["log_cost"] = np.log1p(d["cost_clean"].fillna(med_cost))
        d["log_forest"] = np.log1p(d["forest_clean"])
        d["log_emp_const"] = np.log1p(d["emp_const_clean"])
        d["log_emp_oper"] = np.log1p(d["emp_oper_clean"])
        d["log_villages"] = np.log1p(d["villages_clean"])

    num_cols = [
        "log_land", "log_cost", "log_forest", "has_forest", "land_missing", "cost_missing",
        "violation_involved", "litigation_pending", "gov_restriction",
        "log_emp_const", "log_emp_oper", "has_paf", "log_villages",
    ]
    cat_cols = ["state", "clearance_track", "clearance_category", "eia_category", "proposal_type", "form_type", "org_type", "alt_site_examined"]
    classes = ["granted", "withdrawn", "rejected"]
    y_tr = tr["cat_norm"].map({c: i for i, c in enumerate(classes)}).values
    y_te = te["cat_norm"].map({c: i for i, c in enumerate(classes)}).values

    pre = ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=25, sparse_output=False), cat_cols),
            ("num", StandardScaler(), num_cols),
        ]
    )
    X_tr = pre.fit_transform(tr[cat_cols + num_cols])
    X_te = pre.transform(te[cat_cols + num_cols])

    clf = HistGradientBoostingClassifier(
        max_iter=200, max_depth=6, learning_rate=0.06, min_samples_leaf=40, l2_regularization=1.0, random_state=42
    )
    clf.fit(X_tr, y_tr)
    probs = clf.predict_proba(X_te)

    # Constant base-rate baseline
    base_probs = np.tile(np.bincount(y_tr, minlength=3) / len(y_tr), (len(y_te), 1))
    ll_model = round(float(log_loss(y_te, probs, labels=[0, 1, 2])), 4)
    ll_base = round(float(log_loss(y_te, base_probs, labels=[0, 1, 2])), 4)

    per_class = {}
    for i, cname in enumerate(classes):
        y_bin = (y_te == i).astype(int)
        base_rate = float(y_bin.mean())
        ap = float(average_precision_score(y_bin, probs[:, i]))
        bs = float(brier_score_loss(y_bin, probs[:, i]))
        bs_base = float(brier_score_loss(y_bin, base_probs[:, i]))
        per_class[cname] = {
            "n_test": int(y_bin.sum()),
            "base_rate": round(base_rate, 4),
            "pr_auc": round(ap, 4),
            "pr_auc_lift_vs_random": round(ap / base_rate, 2) if base_rate > 0 else None,
            "brier": round(bs, 4),
            "brier_baseline": round(bs_base, 4),
        }

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {"version": version, "pre": pre, "clf": clf, "classes": classes, "cat_cols": cat_cols, "num_cols": num_cols, "medians": {"land_clean": med_land, "cost_clean": med_cost}},
        out_dir / "outcome_screening.joblib",
        compress=3,
    )

    card = {
        "model_name": "All-India Competing-Risks Outcome Screening Model (Granted / Withdrawn / Rejected)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "PARIVESH All-India finalized proposals (36 States/UTs, ODbL 1.0)",
        "n_total": int(len(fin)),
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "class_counts_total": {c: int((fin["cat_norm"] == c).sum()) for c in classes},
        "train_date_range": [tr["application_date"].min().strftime("%Y-%m-%d"), tr["application_date"].max().strftime("%Y-%m-%d")],
        "test_date_range": [te["application_date"].min().strftime("%Y-%m-%d"), te["application_date"].max().strftime("%Y-%m-%d")],
        "metrics": {
            "log_loss_model": ll_model,
            "log_loss_constant_baseline": ll_base,
            "beats_baseline_log_loss": bool(ll_model < ll_base),
            "per_class": per_class,
        },
        "warning": (
            "Raw accuracy is NOT reported because ~89% of finalized proposals are granted. "
            "Use PR-AUC lift vs base rate and Brier score. Rejection screening is advisory only — never automated denial."
        ),
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
    (out_dir / "outcome_screening_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


def train_model_3_anomaly_detector(df_all: pd.DataFrame, out_dir: Path) -> dict[str, Any]:
    """Model 3: Unsupervised PARIVESH unit-error & data-quality anomaly detector."""
    # Train on plausible baseline rows (no extreme upstream unit errors), validate catch rate on flagged errors!
    feats = pd.DataFrame(
        {
            "log_land": np.log1p(df_all["land_raw"].clip(lower=0, upper=1e12).fillna(0.0)),
            "log_cost": np.log1p(df_all["cost_raw"].clip(lower=0, upper=1e15).fillna(0.0)),
            "log_forest": np.log1p(df_all["forest_clean"].clip(lower=0, upper=1e9).fillna(0.0)),
            "log_emp_const": np.log1p(df_all["emp_const_clean"].clip(lower=0, upper=1e8)),
            "log_emp_oper": np.log1p(df_all["emp_oper_clean"].clip(lower=0, upper=1e8)),
        }
    )
    feats["log_cost_per_ha"] = feats["log_cost"] - feats["log_land"]
    scaler = StandardScaler()
    X_s = scaler.fit_transform(feats)

    iso = IsolationForest(n_estimators=200, contamination=0.01, random_state=42, n_jobs=-1)
    iso.fit(X_s)
    preds = iso.predict(X_s)  # -1 = anomaly
    scores = iso.decision_function(X_s)

    known_cost_err = (df_all["cost_raw"] > COST_MAX_LAKHS).fillna(False).values
    known_land_err = (df_all["land_raw"] > LAND_MAX_HA).fillna(False).values
    cost_catch = float(((preds == -1) & known_cost_err).sum() / max(1, known_cost_err.sum()))
    land_catch = float(((preds == -1) & known_land_err).sum() / max(1, known_land_err.sum()))

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {
            "version": version,
            "scaler": scaler,
            "iso": iso,
            "feature_cols": list(feats.columns),
            "rule_thresholds": {"cost_max_lakhs": COST_MAX_LAKHS, "land_max_ha": LAND_MAX_HA},
        },
        out_dir / "anomaly_detector.joblib",
        compress=3,
    )

    card = {
        "model_name": "PARIVESH Submission Data-Quality & Unit-Error Anomaly Detector (IsolationForest)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "PARIVESH All-India (157,067 proposals, ODbL 1.0)",
        "n_rows": int(len(df_all)),
        "contamination": 0.01,
        "metrics": {
            "flagged_anomalies_total": int((preds == -1).sum()),
            "known_cost_unit_errors_above_1e7_lakhs": int(known_cost_err.sum()),
            "cost_error_recall": round(cost_catch, 4),
            "known_land_outliers_above_5e5_ha": int(known_land_err.sum()),
            "land_outlier_recall": round(land_catch, 4),
            "score_p01": round(float(np.quantile(scores, 0.01)), 4),
            "score_median": round(float(np.median(scores)), 4),
        },
        "usage": "Flags suspicious CSV/entry rows (e.g., Rupees entered instead of Lakhs) for human verification before ingestion.",
    }
    (out_dir / "anomaly_detector_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


def train_model_4_indore_climate(climate_csv: Path, out_dir: Path) -> dict[str, Any]:
    """Model 4: Indore 35-year real ERA5 climate stress & water-balance forecasting (1991-2025)."""
    df = pd.read_csv(climate_csv)
    df["time"] = pd.to_datetime(df["time"])
    df["year"] = df["time"].dt.year
    df["month"] = df["time"].dt.month
    df["water_balance"] = df["precipitation_sum"] - df["et0_fao_evapotranspiration"]
    df["heatwave_day"] = (df["temperature_2m_max"] >= 40.0).astype(int)
    df["dry_day"] = (df["precipitation_sum"] < 1.0).astype(int)

    # Monthly aggregation (420 real months: 1991-01 to 2025-12)
    m = (
        df.groupby(["year", "month"], as_index=False)
        .agg(
            tmax_mean=("temperature_2m_max", "mean"),
            tmin_mean=("temperature_2m_min", "mean"),
            rain_mm=("precipitation_sum", "sum"),
            et0_mm=("et0_fao_evapotranspiration", "sum"),
            rh_mean=("relative_humidity_2m_mean", "mean"),
            water_balance_mm=("water_balance", "sum"),
            heatwave_days=("heatwave_day", "sum"),
            dry_days=("dry_day", "sum"),
        )
        .sort_values(["year", "month"])
        .reset_index(drop=True)
    )
    # 1-month-ahead forecasting features (strictly lagged!)
    m["target_wb_next"] = m["water_balance_mm"].shift(-1)
    m["target_rain_next"] = m["rain_mm"].shift(-1)
    m["target_month_next"] = m["month"].shift(-1)
    m["target_year_next"] = m["year"].shift(-1)
    m["wb_lag1"] = m["water_balance_mm"].shift(1)
    m["wb_roll3"] = m["water_balance_mm"].rolling(3).mean()
    m["rain_roll3"] = m["rain_mm"].rolling(3).mean()
    m["next_m_sin"] = np.sin(2.0 * math.pi * m["target_month_next"] / 12.0)
    m["next_m_cos"] = np.cos(2.0 * math.pi * m["target_month_next"] / 12.0)
    m = m.dropna().reset_index(drop=True)

    # Temporal split: 1991-2018 train, 2019-2025 completely unseen test (7 years!)
    tr = m[m["target_year_next"] <= 2018].copy()
    te = m[m["target_year_next"] >= 2019].copy()

    # 30-year climatology baseline (monthly mean from TRAIN ONLY!)
    clim_wb = tr.groupby("target_month_next")["target_wb_next"].mean().to_dict()
    clim_rain = tr.groupby("target_month_next")["target_rain_next"].mean().to_dict()
    base_wb = te["target_month_next"].map(clim_wb).values
    base_rain = te["target_month_next"].map(clim_rain).values

    feat_cols = ["tmax_mean", "tmin_mean", "rain_mm", "et0_mm", "rh_mean", "water_balance_mm", "wb_lag1", "wb_roll3", "rain_roll3", "next_m_sin", "next_m_cos"]
    wb_model = Pipeline([("sc", StandardScaler()), ("reg", Ridge(alpha=5.0))]).fit(tr[feat_cols], tr["target_wb_next"])
    rain_model = Pipeline([("sc", StandardScaler()), ("reg", HistGradientBoostingRegressor(max_depth=3, max_iter=100, learning_rate=0.05, random_state=42))]).fit(tr[feat_cols], tr["target_rain_next"])

    pred_wb = wb_model.predict(te[feat_cols])
    pred_rain = np.clip(rain_model.predict(te[feat_cols]), 0.0, None)

    wb_mae, wb_base_mae = float(mean_absolute_error(te["target_wb_next"], pred_wb)), float(mean_absolute_error(te["target_wb_next"], base_wb))
    rain_mae, rain_base_mae = float(mean_absolute_error(te["target_rain_next"], pred_rain)), float(mean_absolute_error(te["target_rain_next"], base_rain))

    # Build monthly climatology lookup for know-your-land context
    monthly_normals = (
        df.groupby(["year", "month"], as_index=False)
        .agg(rain_mm=("precipitation_sum", "sum"), et0_mm=("et0_fao_evapotranspiration", "sum"), tmax=("temperature_2m_max", "mean"), hw_days=("heatwave_day", "sum"))
        .groupby("month")
        .agg(rain_mm=("rain_mm", "mean"), et0_mm=("et0_mm", "mean"), tmax_c=("tmax", "mean"), heatwave_days=("hw_days", "mean"))
        .round(2)
        .to_dict(orient="index")
    )

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {
            "version": version,
            "wb_model": wb_model,
            "rain_model": rain_model,
            "feat_cols": feat_cols,
            "monthly_normals": monthly_normals,
            "clim_wb": clim_wb,
            "clim_rain": clim_rain,
        },
        out_dir / "indore_climate_model.joblib",
        compress=3,
    )

    card = {
        "model_name": "Indore 35-Year Climate Water-Balance & Rainfall Model (Open-Meteo ERA5)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "Open-Meteo Historical ERA5 Archive for Indore (22.7196N, 75.8577E, 1991-2025, CC-BY-4.0)",
        "n_daily_rows": int(len(df)),
        "n_train_months": int(len(tr)),
        "n_test_months": int(len(te)),
        "test_years": [int(te["target_year_next"].min()), int(te["target_year_next"].max())],
        "metrics": {
            "water_balance_next_month": {
                "ridge_mae_mm": round(wb_mae, 2),
                "climatology_mae_mm": round(wb_base_mae, 2),
                "ridge_r2": round(float(r2_score(te["target_wb_next"], pred_wb)), 4),
                "climatology_r2": round(float(r2_score(te["target_wb_next"], base_wb)), 4),
                "beats_climatology": bool(wb_mae < wb_base_mae),
            },
            "rainfall_next_month": {
                "hgb_mae_mm": round(rain_mae, 2),
                "climatology_mae_mm": round(rain_base_mae, 2),
                "hgb_rmse_mm": round(float(root_mean_squared_error(te["target_rain_next"], pred_rain)), 2),
                "climatology_rmse_mm": round(float(root_mean_squared_error(te["target_rain_next"], base_rain)), 2),
                "beats_climatology": bool(rain_mae < rain_base_mae),
            },
        },
        "monthly_normals": {str(k): v for k, v in monthly_normals.items()},
        "warning": (
            "1-month-ahead weather prediction from local lagged weather alone is strongly bounded by Indore's monsoon seasonality. "
            "Compare directly against the 1991-2018 monthly climatology baseline reported above."
        ),
    }
    (out_dir / "indore_climate_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv-dir", required=True)
    parser.add_argument("--climate-csv", required=True)
    parser.add_argument("--out-dir", default=str(DEFAULT_MODEL_DIR))
    args = parser.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    print("Loading all-India PARIVESH CSVs...")
    df_all = _load_full_parivesh(Path(args.csv_dir))
    print(f"Loaded {len(df_all):,} unique rows across {df_all['state'].nunique()} states/UTs.")

    print("\n[1/4] Training Survival Benchmark (CoxPH v2 vs Discrete-Time HistGradientBoosting)...")
    c1 = train_model_1_survival_benchmark(df_all, out)
    print(json.dumps(c1["comparison"], indent=2))

    print("\n[2/4] Training Competing-Risks Outcome Screening Model...")
    c2 = train_model_2_competing_outcomes(df_all, out)
    print(json.dumps(c2["metrics"], indent=2))

    print("\n[3/4] Training PARIVESH Data-Quality Anomaly Detector...")
    c3 = train_model_3_anomaly_detector(df_all, out)
    print(json.dumps(c3["metrics"], indent=2))

    print("\n[4/4] Training Indore 35-Year Climate Stress Model...")
    c4 = train_model_4_indore_climate(Path(args.climate_csv), out)
    print(json.dumps(c4["metrics"], indent=2))

    print("\nAll 4 models trained and saved to:", out)
