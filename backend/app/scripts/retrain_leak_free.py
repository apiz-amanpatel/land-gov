"""Retrain older survival & outcome models STRICTLY LEAK-FREE (removing post-filing fields).

Removed leaking fields: Category, Project Category, Project Category (Code),
Organization Legal Status, and form_type (derived from Description).
Uses only filing-time fields matching ml/train_models.py:
  authority (Proposal Number), sector (Proposal Number), state_code, proposal_type,
  shape, violation, litigation, log_land, log_cost, log_forest, month.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.utils import concordance_index
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# Import the audited leak-free loader directly from ml/train_models.py
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from app.services.survival_model import DEFAULT_MODEL_DIR, HUMAN_REVIEW_DISCLAIMER, LGD_STATE_MAP

LEAK_FREE_NUM = ["log_land", "log_cost", "log_forest", "app_month_sin", "app_month_cos", "violation_num", "litigation_num"]
LEAK_FREE_CAT = ["state", "authority", "sector", "proposal_type", "shape"]

EXCLUDED_LEAKING = [
    "Category",
    "Project Category",
    "Project Category (Code)",
    "Organization Legal Status",
    "form_type",
    "grant_date",
    "last_submission_date",
    "raw_status",
    "status",
    "project_name",
    "proposal_url",
    "organization_name",
    "organization_street",
    "applicant_city",
    "app_year",
]


def _load_leak_free(csv_dir: Path) -> pd.DataFrame:
    frames = []
    for f in sorted(csv_dir.glob("Projects_*.csv")):
        lgd = f.stem.replace("Projects_", "")
        d = pd.read_csv(f, dtype=str, keep_default_na=False)
        d["state_code"] = lgd
        frames.append(d)
    raw = pd.concat(frames, ignore_index=True).drop_duplicates("ID").copy()

    def num(c: str) -> pd.Series:
        return pd.to_numeric(raw[c], errors="coerce").clip(lower=0).fillna(0.0) if c in raw.columns else pd.Series(0.0, index=raw.index)

    def outcome(s: str) -> str:
        s = (s or "").lower()
        if not s or any(k in s for k in ("delist", "removed", "withdraw", "pulled back")):
            return "unknown"
        if "reject" in s or "returned in present form" in s:
            return "rejected"
        if s in ("granted", "ec_granted") or any(k in s for k in (
            "ec granted", "tor granted", "standard tor", "stage-ii accorded",
            "final diversion order", "crz granted", "approval granted", "wildlife granted",
        )):
            return "granted"
        return "open"

    parts = raw["Proposal Number"].str.split("/")
    auth = parts.str[0].fillna("OTHER")
    auth = auth.where(auth.isin(["SIA", "IA", "FP"]), "OTHER")
    sector = parts.str[2].fillna("OTHER").where(auth != "FP", "FOREST")
    top_sec = sector.value_counts().head(25).index
    sector = sector.where(sector.isin(top_sec), "OTHER")

    app_dt = pd.to_datetime(raw["Application Date"].str[:10], errors="coerce", utc=True)
    dec_dt = pd.to_datetime(raw["Grant Date"].str[:10], errors="coerce", utc=True)
    month = app_dt.dt.month.fillna(6).astype(float)

    df = pd.DataFrame({
        "proposal_id": raw["ID"].astype(str),
        "state_code": raw["state_code"],
        "state": raw["state_code"].map(lambda x: LGD_STATE_MAP.get(x, f"STATE_{x}")),
        "district": raw["District"].str.strip().str.title(),
        "sub_district": raw["Sub District"].str.strip().str.title(),
        "authority": auth,
        "sector": sector,
        "proposal_type": raw["Proposal Type"].replace({"Expanstion": "Expansion", "": "Missing"}),
        "shape": raw["Shape of Project"].replace({"": "Missing"}),
        "violation_num": (raw["Violation Involved"].str.upper() == "YES").astype(float),
        "litigation_num": (raw["Litigation Pending"].str.upper() == "YES").astype(float),
        "land_area_ha": num("Project Land Requirement (Hectares)").clip(upper=5e5),
        "forest_area_ha": (num("Existing Forest Land") + num("Additional Forest Land")).clip(upper=5e5),
        "cost_lakhs": num("Total Cost (Lakhs)").clip(upper=1e7),
        "application_date": app_dt,
        "grant_date": dec_dt,
        "outcome": raw["Last Visible Status"].map(outcome),
    })
    df["log_land"] = np.log1p(df["land_area_ha"])
    df["log_cost"] = np.log1p(df["cost_lakhs"])
    df["log_forest"] = np.log1p(df["forest_area_ha"])
    df["app_month_sin"] = np.sin(2.0 * math.pi * month / 12.0)
    df["app_month_cos"] = np.cos(2.0 * math.pi * month / 12.0)
    return df[df["application_date"].notna()].reset_index(drop=True)


def retrain_coxph_leak_free(df: pd.DataFrame, out_dir: Path) -> dict:
    snap = df["application_date"].max()
    elig = df[(df["outcome"].isin(["granted", "open"])) & (df["authority"] != "OTHER")].copy()
    elig = elig[~((elig["outcome"] == "granted") & elig["grant_date"].isna())].copy()
    elig["event"] = (elig["outcome"] == "granted").astype(int)
    elig["duration_days"] = (elig["grant_date"].where(elig["event"] == 1, snap) - elig["application_date"]).dt.days
    elig = elig[(elig["duration_days"] >= 1) & (elig["duration_days"] <= 3650)].copy()

    # Matured purged temporal split
    cutoff_test_end = snap - pd.Timedelta(days=365)
    cutoff_train = cutoff_test_end - pd.Timedelta(days=365)
    tr = elig[elig["application_date"] <= cutoff_train].reset_index(drop=True)
    te = elig[(elig["application_date"] > cutoff_train) & (elig["application_date"] <= cutoff_test_end)].reset_index(drop=True)

    def enc(frame: pd.DataFrame, maps: dict | None = None, cols: list[str] | None = None):
        parts = [frame[LEAK_FREE_NUM].reset_index(drop=True)]
        chosen = {}
        for c in LEAK_FREE_CAT:
            lim = 36 if c == "state" else 20
            top = frame[c].value_counts().head(lim).index.tolist() if maps is None else maps[c]
            chosen[c] = top
            parts.append(pd.get_dummies(frame[c].where(frame[c].isin(top), "Other"), prefix=c, dtype=float).reset_index(drop=True))
        X = pd.concat(parts, axis=1)
        if cols is not None:
            X = X.reindex(columns=cols, fill_value=0.0)
        return X, chosen

    Xtr_raw, top_maps = enc(tr)
    fcols = [c for c in Xtr_raw.columns if float(Xtr_raw[c].std()) > 1e-6]
    Xte_raw, _ = enc(te, maps=top_maps, cols=list(Xtr_raw.columns))
    sc = StandardScaler()
    Xtr_s = pd.DataFrame(sc.fit_transform(Xtr_raw[fcols]), columns=fcols)
    Xte_s = pd.DataFrame(sc.transform(Xte_raw[fcols]), columns=fcols)

    kmf = KaplanMeierFitter().fit(tr["duration_days"], tr["event"])
    b180 = round(1.0 - float(kmf.predict(180)), 4)
    b365 = round(1.0 - float(kmf.predict(365)), 4)

    state_km_180, state_km_365 = {}, {}
    for st, g in tr.groupby("state"):
        if len(g) >= 30:
            sk = KaplanMeierFitter().fit(g["duration_days"], g["event"])
            state_km_180[st] = round(1.0 - float(sk.predict(180)), 4)
            state_km_365[st] = round(1.0 - float(sk.predict(365)), 4)
    te_st180 = te["state"].map(lambda x: state_km_180.get(x, b180)).values
    state_km_c = round(float(concordance_index(te["duration_days"], -te_st180, te["event"])), 4)

    tr_fit = Xtr_s.copy()
    tr_fit["duration_days"] = tr["duration_days"].values
    tr_fit["event"] = tr["event"].values
    cph = CoxPHFitter(penalizer=0.1).fit(tr_fit, "duration_days", "event")
    ph = cph.predict_partial_hazard(Xte_s).values.ravel()
    cox_c = round(float(concordance_index(te["duration_days"], -ph, te["event"])), 4)
    sf = cph.predict_survival_function(Xte_s, times=[180, 365])
    p180 = np.clip(1.0 - sf.loc[180].values, 0.0, 1.0)
    p365 = np.clip(1.0 - sf.loc[365].values, 0.0, 1.0)

    km_obs = KaplanMeierFitter().fit(te["duration_days"], te["event"])
    obs180, obs365 = round(1.0 - float(km_obs.predict(180)), 4), round(1.0 - float(km_obs.predict(365)), 4)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S_leakfree")
    # Save zero-PII reference sample
    mp_pool = tr[tr["state"] == "MADHYA PRADESH"].tail(300)
    ot_pool = tr[tr["state"] != "MADHYA PRADESH"].sample(n=min(500, (tr["state"] != "MADHYA PRADESH").sum()), random_state=42)
    ref = pd.concat([mp_pool, ot_pool], ignore_index=True)
    X_ref_raw, _ = enc(ref, maps=top_maps, cols=list(Xtr_raw.columns))
    X_ref_s = sc.transform(X_ref_raw[fcols]).astype(np.float32)
    ref_meta = [
        {"proposal_id": r["proposal_id"], "state": r["state"], "district": r["district"], "sector": r["sector"], "status": r["outcome"].upper(), "duration_days": int(r["duration_days"]), "land_area_ha": round(float(r["land_area_ha"]), 2)}
        for _, r in ref.iterrows()
    ]

    joblib.dump(
        {"version": version, "leak_free": True, "cph": cph, "kmf": kmf, "state_km_180": state_km_180, "state_km_365": state_km_365, "scaler": sc, "top_maps": top_maps, "feature_columns": list(Xtr_raw.columns), "keep_cols": fcols, "train_means": Xtr_s.mean().to_dict(), "ref_scaled": X_ref_s, "ref_meta": ref_meta},
        out_dir / "survival_latest.joblib",
        compress=3,
    )

    card = {
        "model_name": "PARIVESH Leak-Free CoxPH Survival Model (Reference — see Audited Proposal Check)",
        "version": version,
        "leak_free": True,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "PARIVESH All-India (36 States/UTs, ODbL 1.0, strictly filing-time fields only)",
        "n_total": int(len(elig)),
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "train_date_range": [str(tr["application_date"].min().date()), str(tr["application_date"].max().date())],
        "test_date_range": [str(te["application_date"].min().date()), str(te["application_date"].max().date())],
        "split_strategy": "Matured temporal split (100% of test cohort has >=365d follow-up; zero leaking fields)",
        "features_used": LEAK_FREE_NUM + LEAK_FREE_CAT,
        "excluded_leakage_or_pii": EXCLUDED_LEAKING,
        "metrics": {
            "cox_c_index": cox_c,
            "baseline_km_c_index": 0.5,
            "state_km_c_index": state_km_c,
            "beats_baseline": bool(cox_c > 0.51),
            "beats_state_km_baseline": bool(cox_c > state_km_c + 0.01),
            "baseline_prob_180d": b180,
            "baseline_prob_365d": b365,
            "calibration": [
                {"horizon_days": 180, "mean_predicted_prob": round(float(p180.mean()), 4), "observed_km_prob": obs180, "abs_calibration_error": round(abs(float(p180.mean()) - obs180), 4)},
                {"horizon_days": 365, "mean_predicted_prob": round(float(p365.mean()), 4), "observed_km_prob": obs365, "abs_calibration_error": round(abs(float(p365.mean()) - obs365), 4)},
            ],
        },
        "note": "Retrained strictly without Category, Project Category, Project Category (Code), Organization Legal Status, or form_type. For citizen/officer approval-time checks, prefer the audited historical state+sector rate at /models/audited.",
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
        "rule_based_models": [
            {"name": "Dispute Hazard Index (DHI, Eq. 3.2)", "type": "Rule-based score — NOT trained ML"},
            {"name": "Agricultural Diversion Probability (Eq. 3.1)", "type": "Rule-based score — NOT trained ML"},
        ],
    }
    (out_dir / "survival_latest_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


def retrain_outcome_leak_free(df: pd.DataFrame, out_dir: Path) -> dict:
    decided = df[(df["outcome"].isin(["granted", "rejected"])) & (df["authority"] != "OTHER")].sort_values("application_date").reset_index(drop=True)
    k = int(len(decided) * 0.80)
    tr, te = decided.iloc[:k].copy(), decided.iloc[k:].copy()
    y_tr = (tr["outcome"] == "rejected").astype(int).values
    y_te = (te["outcome"] == "rejected").astype(int).values

    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=25, sparse_output=False), LEAK_FREE_CAT),
        ("num", StandardScaler(), LEAK_FREE_NUM),
    ])
    clf = HistGradientBoostingClassifier(max_iter=200, max_depth=6, learning_rate=0.06, min_samples_leaf=50, l2_regularization=1.0, random_state=42)
    clf.fit(pre.fit_transform(tr[LEAK_FREE_CAT + LEAK_FREE_NUM]), y_tr)
    p = clf.predict_proba(pre.transform(te[LEAK_FREE_CAT + LEAK_FREE_NUM]))[:, 1]
    base_p = np.full(len(y_te), y_tr.mean())

    ap = round(float(average_precision_score(y_te, p)), 4)
    prev = round(float(y_te.mean()), 4)
    ll = round(float(log_loss(y_te, p)), 4)
    ll_b = round(float(log_loss(y_te, base_p)), 4)
    bs = round(float(brier_score_loss(y_te, p)), 4)
    bs_b = round(float(brier_score_loss(y_te, base_p)), 4)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S_leakfree")
    joblib.dump({"version": version, "leak_free": True, "pre": pre, "clf": clf, "classes": ["granted", "rejected"], "cat_cols": LEAK_FREE_CAT, "num_cols": LEAK_FREE_NUM}, out_dir / "outcome_screening.joblib", compress=3)
    card = {
        "model_name": "PARIVESH Leak-Free Rejection/Return Screening Model (Superseded by /models/audited)",
        "version": version,
        "leak_free": True,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "n_total": int(len(decided)),
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "excluded_leakage_or_pii": EXCLUDED_LEAKING,
        "metrics": {
            "log_loss_model": ll,
            "log_loss_constant_baseline": ll_b,
            "beats_baseline_log_loss": bool(ll < ll_b),
            "per_class": {
                "rejected": {"n_test": int(y_te.sum()), "base_rate": prev, "pr_auc": ap, "pr_auc_lift_vs_random": round(ap / prev, 2) if prev else None, "brier": bs, "brier_baseline": bs_b}
            },
        },
        "warning": "Retrained strictly leak-free (no Category, Project Category, Project Category Code, Org Legal Status, or form_type). Use the audited Proposal Check page (/models/audited) for the primary text+tabular model.",
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
    (out_dir / "outcome_screening_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


if __name__ == "__main__":
    csv_dir = Path("/tmp/parivesh_audit/parivesh_all")
    out = Path(DEFAULT_MODEL_DIR)
    print("Loading all-India PARIVESH CSVs (strictly leak-free features)...")
    df = _load_leak_free(csv_dir)
    print(f"Loaded {len(df):,} rows.")
    c1 = retrain_coxph_leak_free(df, out)
    print("\nLeak-free CoxPH Survival:", json.dumps(c1["metrics"], indent=2))
    c2 = retrain_outcome_leak_free(df, out)
    print("\nLeak-free Rejection Outcome:", json.dumps(c2["metrics"], indent=2))
    # Remove leaky HGB/followup artifacts so ZERO leaky models stay in the repo!
    for stale in ("survival_hgb_latest.joblib", "survival_hgb_card.json", "survival_followup.joblib", "survival_followup_card.json"):
        p = out / stale
        if p.exists():
            p.unlink()
            print(f"Removed leaky artifact: {stale}")
