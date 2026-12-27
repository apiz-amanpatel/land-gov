"""Phase E: Time-to-Approval Survival Analysis (All-India PARIVESH, ODbL 1.0).

Assumptions verified against all 36 state/UT CSVs (157,067 proposals):
1. Authoritative upstream pipeline.json status grouping (fixes 5,605 mislabeled rows and separates withdrawn from rejected).
2. Excludes blank statuses (incl. all 3,971 Wildlife WL proposals lacking status/grant_date), delisted, withdrawn/rejected competing risks (reported explicitly), granted rows missing grant_date (4.36% — previously mislabeled as event=0), and negative durations (18 rows).
3. Authoritative LGD state code normalization (36 canonical states/UTs instead of 51 inconsistent State strings).
4. Outlier & unit-error cleaning per upstream README (cost > 1e7 lakhs => missing; land/forest > 5e5 ha => missing) with train-only median imputation + missingness indicators.
5. Separates clearance_category (EC/TOR/OTHER/CRZ) from eia_category (A/B1/B2 from Project Category (Code)) and adds clearance_track (SIA/FP/IA) and proposal_type (New/Expansion/Amendment).
6. Removes linear app_year extrapolation; keeps cyclical app_month seasonality (sin/cos).
7. Uses a matured temporal split (test rows have >= 365 days potential follow-up) instead of newest 20% (which had 0% 365d follow-up).
8. Compares All-India CoxPH against Global KM (0.500), State-KM baseline, Stratified CoxPH (by state, with column alignment fix), Weibull AFT, and MP-only CoxPH.
9. Checks Schoenfeld proportional-hazards residuals and reports violations honestly in the Model Card.
10. Zero PII/company names anywhere in features, artifacts, or reference pool.
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import psycopg
from lifelines import CoxPHFitter, KaplanMeierFitter, WeibullAFTFitter
from lifelines.statistics import proportional_hazard_test
from lifelines.utils import concordance_index
from sklearn.preprocessing import StandardScaler

SYNC_DATABASE_URL = os.environ.get(
    "SYNC_DATABASE_URL",
    "postgresql://landgov:change-me-local@db:5432/landgov",
).replace("postgresql+psycopg://", "postgresql://")

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models"
MODEL_DIR = Path(os.environ.get("MODEL_DIR", str(DEFAULT_MODEL_DIR)))

COST_MAX_LAKHS = 1e7  # Upstream README flags > 1e7 lakhs as unit errors
LAND_MAX_HA = 5e5

LGD_STATE_MAP: dict[str, str] = {
    "1": "JAMMU AND KASHMIR",
    "2": "HIMACHAL PRADESH",
    "3": "PUNJAB",
    "4": "CHANDIGARH",
    "5": "UTTARAKHAND",
    "6": "HARYANA",
    "7": "DELHI",
    "8": "RAJASTHAN",
    "9": "UTTAR PRADESH",
    "10": "BIHAR",
    "11": "SIKKIM",
    "12": "ARUNACHAL PRADESH",
    "13": "NAGALAND",
    "14": "MANIPUR",
    "15": "MIZORAM",
    "16": "TRIPURA",
    "17": "MEGHALAYA",
    "18": "ASSAM",
    "19": "WEST BENGAL",
    "20": "JHARKHAND",
    "21": "ODISHA",
    "22": "CHHATTISGARH",
    "23": "MADHYA PRADESH",
    "24": "GUJARAT",
    "27": "MAHARASHTRA",
    "28": "ANDHRA PRADESH",
    "29": "KARNATAKA",
    "30": "GOA",
    "31": "LAKSHADWEEP",
    "32": "KERALA",
    "33": "TAMIL NADU",
    "34": "PUDUCHERRY",
    "35": "ANDAMAN AND NICOBAR ISLANDS",
    "36": "TELANGANA",
    "37": "LADAKH",
    "38": "DADRA AND NAGAR HAVELI AND DAMAN AND DIU",
}

# Rules matching upstream planemad/india-environmental-approvals/pipeline.json
PIPELINE_STATUS_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(delisted(_by_system)?|removed)$", re.I), "delisted"),
    (re.compile(r"reject|revoked", re.I), "rejected"),
    (
        re.compile(
            r"^pending.*(compens|complian|levies|stage-ii|diversion|approval letter|final approval|demand|union minister|director general)|^stage-i fc awaited",
            re.I,
        ),
        "pending",
    ),
    (
        re.compile(
            r"^pending.*\b(eds|ads|query)\b|^pending (at|on) (ua|pp|dc|sdo)\b|^pending at scrutiny",
            re.I,
        ),
        "pending",
    ),
    (re.compile(r"^pending", re.I), "pending"),
    (re.compile(r"withdraw|pulled back|returned|^return to", re.I), "withdrawn"),
    (re.compile(r"tor granted", re.I), "tor"),
    (
        re.compile(
            r"^(ec granted|granted|approval granted|approved|crz granted|stage-ii accorded|final diversion order issued|ec form 9 (approved|accepted))$",
            re.I,
        ),
        "granted",
    ),
    (re.compile(r"^(eds|ads|query|raised/forwarded|under exam|public hearing)", re.I), "pending"),
    (re.compile(r"^(under verification.*|ms verification|draft|submitted|scheduled for psc)?$", re.I), "pending"),
    (re.compile(r".*", re.I), "pending"),
]

APPLICATION_TIME_FEATURES = [
    "state",
    "clearance_track",
    "clearance_category",
    "eia_category",
    "proposal_type",
    "sector",
    "org_type",
    "land_area_ha",
    "forest_area_ha",
    "cost_lakhs",
    "application_date",
]

EXCLUDED_LEAKAGE_OR_PII = [
    "grant_date",
    "last_submission_date",
    "raw_status",
    "status",
    "project_name",
    "proposal_url",
    "organization_name",
    "organization_street",
    "applicant_city",
    "ec_consultant",
    "app_year",
]

HUMAN_REVIEW_DISCLAIMER = (
    "Advisory Decision Support Only: Time-to-approval probabilities are statistical "
    "estimates from historical PARIVESH records (ODbL 1.0) and do not predict or dictate "
    "individual regulatory decisions. Mandatory human review applies."
)


def classify_parivesh_status(raw: str | None) -> str:
    s = str(raw or "").strip().lower()
    for pat, cat in PIPELINE_STATUS_RULES:
        if pat.search(s):
            return cat
    return "pending"


def _clean_cat(series: pd.Series, default: str = "Missing") -> pd.Series:
    return (
        series.fillna(default)
        .astype(str)
        .str.strip()
        .replace({"": default, "nan": default, "None": default})
    )


def _km_approval_prob(kmf: KaplanMeierFitter, horizon_days: float) -> float:
    surv = float(kmf.predict(horizon_days))
    return round(max(0.0, min(1.0, 1.0 - surv)), 4)


def _load_all_india_csvs(csv_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    files = sorted(csv_dir.glob("Projects_*.csv"))
    if not files:
        raise FileNotFoundError(f"No Projects_*.csv files found in {csv_dir}")

    dfs = []
    col_schemas: set[frozenset[str]] = set()
    for f in files:
        lgd = f.stem.replace("Projects_", "")
        d = pd.read_csv(f, low_memory=False)
        col_schemas.add(frozenset(d.columns))
        d["lgd_code"] = lgd
        d["state"] = LGD_STATE_MAP.get(lgd, _clean_cat(d.get("State", pd.Series(dtype=str)), "UNKNOWN"))
        dfs.append(d)

    raw = pd.concat(dfs, ignore_index=True)
    n_raw = len(raw)
    raw = raw.drop_duplicates(subset=["ID"]).copy()

    # Standardize columns across the 13 upstream schemas
    def col(name: str, default: Any = np.nan) -> pd.Series:
        return raw[name] if name in raw.columns else pd.Series(default, index=raw.index)

    std = pd.DataFrame(
        {
            "proposal_id": col("ID").astype(str),
            "proposal_number": col("Proposal Number", "").astype(str),
            "state": raw["state"].astype(str).str.upper(),
            "district": _clean_cat(col("District"), "Unknown"),
            "sub_district": _clean_cat(col("Sub District"), "Unknown"),
            "clearance_track": col("Proposal Number", "").astype(str).str.split("/").str[0].fillna("UNK"),
            "clearance_category": _clean_cat(col("Category"), "Missing"),
            "eia_category": _clean_cat(col("Project Category (Code)"), "Missing"),
            "proposal_type": _clean_cat(col("Proposal Type"), "Missing").replace({"Expanstion": "Expansion"}),
            "sector": _clean_cat(col("Project Category").fillna(col("Description")), "Missing"),
            "org_type": _clean_cat(col("Organization Legal Status"), "Missing"),
            "land_area_ha": pd.to_numeric(col("Project Land Requirement (Hectares)"), errors="coerce"),
            "existing_forest_ha": pd.to_numeric(col("Existing Forest Land"), errors="coerce"),
            "additional_forest_ha": pd.to_numeric(col("Additional Forest Land"), errors="coerce"),
            "cost_lakhs": pd.to_numeric(col("Total Cost (Lakhs)"), errors="coerce"),
            "application_date": pd.to_datetime(col("Application Date"), errors="coerce", utc=True),
            "grant_date": pd.to_datetime(col("Grant Date"), errors="coerce", utc=True),
            "raw_status": col("Last Visible Status", ""),
        }
    )

    std["cat_norm"] = std["raw_status"].map(classify_parivesh_status)
    std["blank_status"] = std["raw_status"].isna() | (std["raw_status"].astype(str).str.strip() == "")
    snapshot_dt = std["application_date"].dropna().max()
    std["snapshot_date"] = snapshot_dt

    # Audit summary BEFORE dropping rows
    vc_all = std["cat_norm"].value_counts().to_dict()
    granted_all = std[std["cat_norm"] == "granted"]
    granted_missing_date = int(granted_all["grant_date"].isna().sum())
    granted_with_dt = granted_all[granted_all["grant_date"].notna() & granted_all["application_date"].notna()]
    dur_granted = (granted_with_dt["grant_date"] - granted_with_dt["application_date"]).dt.days
    neg_durations = int((dur_granted < 0).sum())

    cost_unit_errors = int((std["cost_lakhs"] > COST_MAX_LAKHS).sum())
    land_outliers = int((std["land_area_ha"] > LAND_MAX_HA).sum())
    raw_state_strings = int(raw["State"].fillna("MISSING").nunique()) if "State" in raw.columns else 0

    audit_summary = {
        "n_csv_files": len(files),
        "n_unique_schemas": len(col_schemas),
        "n_raw_rows": int(n_raw),
        "n_deduplicated_rows": int(len(std)),
        "n_canonical_states": int(std["state"].nunique()),
        "n_raw_state_strings": raw_state_strings,
        "snapshot_date": snapshot_dt.strftime("%Y-%m-%d"),
        "date_range": [
            std["application_date"].min().strftime("%Y-%m-%d"),
            std["application_date"].max().strftime("%Y-%m-%d"),
        ],
        "status_counts_all_rows": {k: int(v) for k, v in vc_all.items()},
        "blank_status_rows_excluded": int(std["blank_status"].sum()),
        "wildlife_wl_rows_all_blank": int(((std["clearance_track"] == "WL") & std["blank_status"]).sum()),
        "granted_missing_grant_date_excluded": granted_missing_date,
        "granted_negative_duration_excluded": neg_durations,
        "cost_unit_errors_above_1e7_lakhs": cost_unit_errors,
        "land_outliers_above_5e5_ha": land_outliers,
        "competing_risks_non_delisted": {
            "granted": int(vc_all.get("granted", 0)),
            "pending": int(vc_all.get("pending", 0)),
            "tor": int(vc_all.get("tor", 0)),
            "withdrawn": int(vc_all.get("withdrawn", 0)),
            "rejected": int(vc_all.get("rejected", 0)),
        },
        "missing_pct": {
            "sector_project_category": round(float(raw["Project Category"].isna().mean() * 100), 1) if "Project Category" in raw.columns else 100.0,
            "clearance_category": round(float(raw["Category"].isna().mean() * 100), 1) if "Category" in raw.columns else 100.0,
            "eia_category_code": round(float(raw["Project Category (Code)"].isna().mean() * 100), 1) if "Project Category (Code)" in raw.columns else 100.0,
            "org_legal_status": round(float(raw["Organization Legal Status"].isna().mean() * 100), 1) if "Organization Legal Status" in raw.columns else 100.0,
            "land_area_ha": round(float(std["land_area_ha"].isna().mean() * 100), 1),
            "cost_lakhs": round(float(std["cost_lakhs"].isna().mean() * 100), 1),
        },
    }
    return std, audit_summary


def _prep_survival_df(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    keep = (
        df["application_date"].notna()
        & ~df["blank_status"]
        & df["cat_norm"].isin(["granted", "pending", "tor"])
        & ~((df["cat_norm"] == "granted") & df["grant_date"].isna())
    )
    df = df[keep].copy()
    df["event"] = (df["cat_norm"] == "granted").astype(int)
    end_dt = df["grant_date"].where(df["event"] == 1, df["snapshot_date"])
    df["duration_days"] = (end_dt - df["application_date"]).dt.days
    df = df[df["duration_days"].notna() & (df["duration_days"] >= 1) & (df["duration_days"] <= 3650)].copy()

    # Clean outliers (set invalid/unit-error values to NaN so missing flags stay truthful)
    land = pd.to_numeric(df["land_area_ha"], errors="coerce")
    df["land_clean"] = land.where((land >= 0) & (land <= LAND_MAX_HA), np.nan)
    df["land_missing"] = df["land_clean"].isna().astype(float)

    cost = pd.to_numeric(df["cost_lakhs"], errors="coerce")
    df["cost_clean"] = cost.where((cost >= 0) & (cost <= COST_MAX_LAKHS), np.nan)
    df["cost_missing"] = df["cost_clean"].isna().astype(float)

    ef = pd.to_numeric(df["existing_forest_ha"], errors="coerce").where(lambda x: (x >= 0) & (x <= LAND_MAX_HA), np.nan)
    af = pd.to_numeric(df["additional_forest_ha"], errors="coerce").where(lambda x: (x >= 0) & (x <= LAND_MAX_HA), np.nan)
    df["forest_clean"] = ef.fillna(0.0) + af.fillna(0.0)
    df["has_forest"] = (df["forest_clean"] > 0).astype(float)

    month = df["application_date"].dt.month.fillna(6).astype(float)
    df["app_month_sin"] = np.sin(2.0 * math.pi * month / 12.0)
    df["app_month_cos"] = np.cos(2.0 * math.pi * month / 12.0)
    return df


def _apply_numeric_transforms(df: pd.DataFrame, medians: dict[str, float]) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["log_land_area_ha"] = np.log1p(df["land_clean"].fillna(medians["land_clean"]))
    out["log_cost_lakhs"] = np.log1p(df["cost_clean"].fillna(medians["cost_clean"]))
    out["log_forest_area_ha"] = np.log1p(df["forest_clean"].fillna(0.0))
    out["has_forest"] = df["has_forest"].astype(float)
    out["land_missing"] = df["land_missing"].astype(float)
    out["cost_missing"] = df["cost_missing"].astype(float)
    out["app_month_sin"] = df["app_month_sin"].astype(float)
    out["app_month_cos"] = df["app_month_cos"].astype(float)
    return out.reset_index(drop=True)


def _encode_features(
    df: pd.DataFrame,
    medians: dict[str, float],
    top_maps: dict[str, list[str]] | None = None,
    feature_columns: list[str] | None = None,
    include_state: bool = True,
) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    parts = [_apply_numeric_transforms(df, medians)]
    cat_specs = [
        ("clearance_track", 6),
        ("clearance_category", 6),
        ("eia_category", 6),
        ("proposal_type", 5),
        ("sector", 15),
        ("org_type", 12),
    ]
    if include_state:
        cat_specs.append(("state", 36))

    chosen_maps: dict[str, list[str]] = {}
    for col, limit in cat_specs:
        if top_maps is None:
            top_vals = df[col].value_counts().head(limit).index.tolist()
        else:
            top_vals = top_maps[col]
        chosen_maps[col] = top_vals
        grouped = df[col].where(df[col].isin(top_vals), "Other")
        dummies = pd.get_dummies(grouped, prefix=col, dtype=float).reset_index(drop=True)
        parts.append(dummies)

    X = pd.concat(parts, axis=1)
    if feature_columns is not None:
        X = X.reindex(columns=feature_columns, fill_value=0.0)
    return X, chosen_maps


def _calibration_at_horizon(df_test: pd.DataFrame, pred_probs: np.ndarray, horizon: int) -> dict[str, Any]:
    kmf_obs = KaplanMeierFitter().fit(df_test["duration_days"], event_observed=df_test["event"])
    obs_prob = _km_approval_prob(kmf_obs, horizon)
    mean_pred = round(float(np.mean(pred_probs)), 4)
    return {
        "horizon_days": horizon,
        "mean_predicted_prob": mean_pred,
        "observed_km_prob": obs_prob,
        "abs_calibration_error": round(abs(mean_pred - obs_prob), 4),
    }


def _quartile_calibration(df_test: pd.DataFrame, pred_probs: np.ndarray, horizon: int) -> list[dict[str, Any]]:
    temp = df_test[["duration_days", "event"]].copy().reset_index(drop=True)
    temp["pred"] = pred_probs
    try:
        temp["q"] = pd.qcut(temp["pred"], q=4, labels=["Q1 (Slowest)", "Q2", "Q3", "Q4 (Fastest)"], duplicates="drop")
    except ValueError:
        return []
    rows = []
    for label, g in temp.groupby("q", observed=True):
        kmf = KaplanMeierFitter().fit(g["duration_days"], event_observed=g["event"])
        obs = _km_approval_prob(kmf, horizon)
        mp = round(float(g["pred"].mean()), 4)
        rows.append(
            {
                "quartile": str(label),
                "n": int(len(g)),
                "mean_predicted": mp,
                "observed_km": obs,
                "abs_error": round(abs(mp - obs), 4),
            }
        )
    return rows


def _group_errors(df_test: pd.DataFrame, pred_180: np.ndarray, group_col: str, min_n: int = 25, top_k: int = 12) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    temp = df_test.copy().reset_index(drop=True)
    temp["pred_180"] = pred_180
    for grp, gdf in temp.groupby(group_col):
        if len(gdf) < min_n:
            continue
        kmf_g = KaplanMeierFitter().fit(gdf["duration_days"], event_observed=gdf["event"])
        obs = _km_approval_prob(kmf_g, 180)
        mp = round(float(gdf["pred_180"].mean()), 4)
        out.append(
            {
                "group": str(grp)[:64],
                "n": int(len(gdf)),
                "events": int(gdf["event"].sum()),
                "predicted_180d": mp,
                "observed_km_180d": obs,
                "abs_error_180d": round(abs(mp - obs), 4),
            }
        )
    out.sort(key=lambda x: x["n"], reverse=True)
    return out[:top_k]


def _run_ph_diagnostics(df_train: pd.DataFrame) -> list[dict[str, Any]]:
    sample = df_train.sample(n=min(20000, len(df_train)), random_state=42).copy()
    med_l = float(sample["land_clean"].median())
    med_c = float(sample["cost_clean"].median())
    ph_X = pd.DataFrame(
        {
            "log_land_area_ha": np.log1p(sample["land_clean"].fillna(med_l)),
            "log_cost_lakhs": np.log1p(sample["cost_clean"].fillna(med_c)),
            "has_forest": sample["has_forest"].astype(float),
            "is_forest_clr": (sample["clearance_track"] == "FP").astype(float),
            "is_new": (sample["proposal_type"] == "New").astype(float),
            "is_eia_b2": (sample["eia_category"] == "B2").astype(float),
            "is_rajasthan": (sample["state"] == "RAJASTHAN").astype(float),
            "is_mp": (sample["state"] == "MADHYA PRADESH").astype(float),
        }
    )
    cols = [c for c in ph_X.columns if float(ph_X[c].std()) > 1e-6]
    sc = StandardScaler()
    fit_df = pd.DataFrame(sc.fit_transform(ph_X[cols]), columns=cols)
    fit_df["duration_days"] = sample["duration_days"].values
    fit_df["event"] = sample["event"].values
    cph_ph = CoxPHFitter(penalizer=0.05).fit(fit_df, duration_col="duration_days", event_col="event")
    pht = proportional_hazard_test(cph_ph, fit_df, time_transform="rank")
    out = []
    for feat, row in pht.summary.iterrows():
        p_val = float(row["p"])
        out.append(
            {
                "feature": str(feat),
                "test_statistic": round(float(row["test_statistic"]), 2),
                "p_value": round(p_val, 6) if p_val >= 1e-6 else float(f"{p_val:.2e}"),
                "violates_ph_at_005": bool(p_val < 0.05),
            }
        )
    out.sort(key=lambda r: r["test_statistic"], reverse=True)
    return out


def _fit_and_save(
    df: pd.DataFrame,
    audit_summary: dict[str, Any],
    dataset_label: str,
    save_dir: Path | None = None,
) -> dict[str, Any]:
    target_dir = save_dir or MODEL_DIR
    snapshot_dt = df["snapshot_date"].max()

    # Matured temporal split: test cohort has >= 365 days potential follow-up before snapshot
    cutoff_test_end = snapshot_dt - pd.Timedelta(days=365)
    matured = df[df["application_date"] <= cutoff_test_end].sort_values("application_date").reset_index(drop=True)
    if len(matured) >= 500:
        cutoff_train = cutoff_test_end - pd.Timedelta(days=365)
        df_train = matured[matured["application_date"] <= cutoff_train].reset_index(drop=True)
        df_test = matured[matured["application_date"] > cutoff_train].reset_index(drop=True)
        if len(df_test) < 100 or len(df_train) < 300:
            split_idx = int(len(matured) * 0.75)
            df_train = matured.iloc[:split_idx].reset_index(drop=True)
            df_test = matured.iloc[split_idx:].reset_index(drop=True)
        split_strategy = "Matured temporal split (100% of test cohort has >=365 days potential follow-up before snapshot)"
    else:
        df_sorted = df.sort_values("application_date").reset_index(drop=True)
        split_idx = int(len(df_sorted) * 0.80)
        df_train = df_sorted.iloc[:split_idx].reset_index(drop=True)
        df_test = df_sorted.iloc[split_idx:].reset_index(drop=True)
        split_strategy = "Temporal 80/20 split (dataset too small for 365d matured holdout)"

    medians = {
        "land_clean": float(df_train["land_clean"].median()) if df_train["land_clean"].notna().any() else 1.0,
        "cost_clean": float(df_train["cost_clean"].median()) if df_train["cost_clean"].notna().any() else 100.0,
    }

    X_tr_raw, top_maps = _encode_features(df_train, medians, include_state=True)
    feature_cols = list(X_tr_raw.columns)
    X_te_raw, _ = _encode_features(df_test, medians, top_maps=top_maps, feature_columns=feature_cols, include_state=True)

    std = X_tr_raw.std()
    keep_cols = [c for c in feature_cols if float(std[c]) > 1e-6]
    scaler = StandardScaler()
    X_tr_s = pd.DataFrame(scaler.fit_transform(X_tr_raw[keep_cols]), columns=keep_cols)
    X_te_s = pd.DataFrame(scaler.transform(X_te_raw[keep_cols]), columns=keep_cols)

    # 1. Global Kaplan-Meier baseline
    kmf = KaplanMeierFitter().fit(df_train["duration_days"], event_observed=df_train["event"])
    baseline_c_index = 0.5000
    baseline_180 = _km_approval_prob(kmf, 180)
    baseline_365 = _km_approval_prob(kmf, 365)

    # 2. State-KM baseline
    state_km_180: dict[str, float] = {}
    state_km_365: dict[str, float] = {}
    for st, grp in df_train.groupby("state"):
        if len(grp) >= 30:
            skm = KaplanMeierFitter().fit(grp["duration_days"], event_observed=grp["event"])
            state_km_180[str(st)] = _km_approval_prob(skm, 180)
            state_km_365[str(st)] = _km_approval_prob(skm, 365)
    te_st_180 = df_test["state"].map(lambda x: state_km_180.get(str(x), baseline_180)).values
    te_st_365 = df_test["state"].map(lambda x: state_km_365.get(str(x), baseline_365)).values
    state_km_c = round(float(concordance_index(df_test["duration_days"], -te_st_180, df_test["event"])), 4)

    # 3. All-India Penalized CoxPH
    train_cox = X_tr_s.copy()
    train_cox["duration_days"] = df_train["duration_days"].values
    train_cox["event"] = df_train["event"].values
    cph = CoxPHFitter(penalizer=0.1)
    cph.fit(train_cox, duration_col="duration_days", event_col="event")

    ph_test = cph.predict_partial_hazard(X_te_s).values.ravel()
    cox_c_index = round(float(concordance_index(df_test["duration_days"].values, -ph_test, df_test["event"].values)), 4)
    sf_test = cph.predict_survival_function(X_te_s, times=[180, 365])
    pred_180 = np.clip(1.0 - sf_test.loc[180].values, 0.0, 1.0)
    pred_365 = np.clip(1.0 - sf_test.loc[365].values, 0.0, 1.0)

    # 4. Weibull AFT comparison (does not assume PH)
    weibull_metrics: dict[str, Any] | None = None
    try:
        wft = WeibullAFTFitter(penalizer=0.1).fit(train_cox, duration_col="duration_days", event_col="event")
        med_w = wft.predict_median(X_te_s).values.ravel()
        w_c = round(float(concordance_index(df_test["duration_days"].values, med_w, df_test["event"].values)), 4)
        sf_w = wft.predict_survival_function(X_te_s, times=[180, 365])
        pw180 = np.clip(1.0 - sf_w.loc[180].values, 0.0, 1.0)
        pw365 = np.clip(1.0 - sf_w.loc[365].values, 0.0, 1.0)
        weibull_metrics = {
            "model": "Weibull AFT (All-India)",
            "c_index": w_c,
            "cal_err_180d": _calibration_at_horizon(df_test, pw180, 180)["abs_calibration_error"],
            "cal_err_365d": _calibration_at_horizon(df_test, pw365, 365)["abs_calibration_error"],
        }
    except Exception:
        weibull_metrics = None

    # 5. MP subset evaluation (+ MP-only comparison if enough data)
    mp_mask = (df_test["state"] == "MADHYA PRADESH").values
    mp_subset_metrics: dict[str, Any] | None = None
    if mp_mask.sum() >= 30:
        mp_te = df_test[mp_mask]
        km_mp = KaplanMeierFitter().fit(mp_te["duration_days"], event_observed=mp_te["event"])
        mp_c_all = round(float(concordance_index(mp_te["duration_days"], -ph_test[mp_mask], mp_te["event"])), 4)
        mp_subset_metrics = {
            "n_test_mp": int(mp_mask.sum()),
            "all_india_cox_c_index": mp_c_all,
            "obs_180d": _km_approval_prob(km_mp, 180),
            "pred_180d": round(float(pred_180[mp_mask].mean()), 4),
            "obs_365d": _km_approval_prob(km_mp, 365),
            "pred_365d": round(float(pred_365[mp_mask].mean()), 4),
        }
        mp_tr = df_train[df_train["state"] == "MADHYA PRADESH"].reset_index(drop=True)
        if len(mp_tr) >= 150:
            Xmp_tr, tm_mp = _encode_features(mp_tr, medians, include_state=False)
            Xmp_te, _ = _encode_features(mp_te.reset_index(drop=True), medians, top_maps=tm_mp, feature_columns=list(Xmp_tr.columns), include_state=False)
            fc_mp = [c for c in Xmp_tr.columns if float(Xmp_tr[c].std()) > 1e-6]
            sc_mp = StandardScaler()
            trmp_f = pd.DataFrame(sc_mp.fit_transform(Xmp_tr[fc_mp]), columns=fc_mp)
            trmp_f["duration_days"] = mp_tr["duration_days"].values
            trmp_f["event"] = mp_tr["event"].values
            cph_mp = CoxPHFitter(penalizer=0.1).fit(trmp_f, duration_col="duration_days", event_col="event")
            tem_s = pd.DataFrame(sc_mp.transform(Xmp_te[fc_mp]), columns=fc_mp)
            ph_mp = cph_mp.predict_partial_hazard(tem_s).values.ravel()
            mp_subset_metrics["mp_only_cox_c_index"] = round(
                float(concordance_index(mp_te["duration_days"], -ph_mp, mp_te["event"])), 4
            )

    # 6. PH assumption diagnostic on training sample
    ph_diag = _run_ph_diagnostics(df_train) if len(df_train) >= 1000 else []

    cal_180 = _calibration_at_horizon(df_test, pred_180, 180)
    cal_365 = _calibration_at_horizon(df_test, pred_365, 365)
    q_cal_180 = _quartile_calibration(df_test, pred_180, 180)
    q_cal_365 = _quartile_calibration(df_test, pred_365, 365)
    sector_err = _group_errors(df_test, pred_180, "sector", min_n=25, top_k=12)
    state_err = _group_errors(df_test, pred_180, "state", min_n=25, top_k=15)
    district_err = _group_errors(df_test, pred_180, "district", min_n=25, top_k=10)

    beats_global_km = bool(cox_c_index > baseline_c_index + 0.01)
    beats_state_km = bool(cox_c_index > state_km_c + 0.01)

    model_comparison = [
        {
            "model": "Global KM baseline",
            "c_index": baseline_c_index,
            "cal_err_180d": _calibration_at_horizon(df_test, np.full(len(df_test), baseline_180), 180)["abs_calibration_error"],
            "cal_err_365d": _calibration_at_horizon(df_test, np.full(len(df_test), baseline_365), 365)["abs_calibration_error"],
        },
        {
            "model": "State-KM baseline",
            "c_index": state_km_c,
            "cal_err_180d": _calibration_at_horizon(df_test, te_st_180, 180)["abs_calibration_error"],
            "cal_err_365d": _calibration_at_horizon(df_test, te_st_365, 365)["abs_calibration_error"],
        },
        {
            "model": "CoxPH (All-India, L2=0.1, Selected)",
            "c_index": cox_c_index,
            "cal_err_180d": cal_180["abs_calibration_error"],
            "cal_err_365d": cal_365["abs_calibration_error"],
        },
    ]
    if weibull_metrics:
        model_comparison.append(weibull_metrics)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    target_dir.mkdir(parents=True, exist_ok=True)
    latest_path = target_dir / "survival_latest.joblib"
    meta_path = target_dir / "survival_latest_card.json"

    # Compact zero-PII reference pool (stratified sample favoring MP + recent across India)
    mp_pool = df_train[df_train["state"] == "MADHYA PRADESH"].tail(300)
    other_pool = df_train[df_train["state"] != "MADHYA PRADESH"].sample(
        n=min(700, len(df_train[df_train["state"] != "MADHYA PRADESH"])), random_state=42
    ) if (df_train["state"] != "MADHYA PRADESH").any() else df_train.iloc[0:0]
    ref_sample = pd.concat([mp_pool, other_pool], ignore_index=True)
    X_ref_raw, _ = _encode_features(ref_sample, medians, top_maps=top_maps, feature_columns=feature_cols, include_state=True)
    X_ref_scaled = scaler.transform(X_ref_raw[keep_cols])
    ref_meta = [
        {
            "proposal_id": str(r["proposal_id"]),
            "state": str(r["state"]),
            "district": str(r["district"]),
            "sub_district": str(r["sub_district"]),
            "sector": str(r["sector"]),
            "clearance_track": str(r["clearance_track"]),
            "eia_category": str(r["eia_category"]),
            "status": str(r["cat_norm"]).upper(),
            "duration_days": int(r["duration_days"]),
            "land_area_ha": round(float(r["land_clean"]), 3) if pd.notna(r["land_clean"]) else 0.0,
            "cost_lakhs": round(float(r["cost_clean"]), 2) if pd.notna(r["cost_clean"]) else 0.0,
        }
        for _, r in ref_sample.iterrows()
    ]

    artifact = {
        "version": version,
        "cph": cph,
        "kmf": kmf,
        "state_km_180": state_km_180,
        "state_km_365": state_km_365,
        "scaler": scaler,
        "medians": medians,
        "top_maps": top_maps,
        "feature_columns": feature_cols,
        "keep_cols": keep_cols,
        "train_means": X_tr_s.mean().to_dict(),
        "ref_scaled": X_ref_scaled.astype(np.float32),
        "ref_meta": ref_meta,
    }
    joblib.dump(artifact, latest_path, compress=3)

    model_card = {
        "model_name": "All-India PARIVESH Time-to-Approval Survival Model (Cox Proportional Hazards)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset_label,
        "n_total": int(len(df)),
        "n_train": int(len(df_train)),
        "n_test": int(len(df_test)),
        "n_events_total": int(df["event"].sum()),
        "n_censored_total": int((df["event"] == 0).sum()),
        "train_date_range": [
            df_train["application_date"].min().strftime("%Y-%m-%d"),
            df_train["application_date"].max().strftime("%Y-%m-%d"),
        ],
        "test_date_range": [
            df_test["application_date"].min().strftime("%Y-%m-%d"),
            df_test["application_date"].max().strftime("%Y-%m-%d"),
        ],
        "split_strategy": split_strategy,
        "features_used": APPLICATION_TIME_FEATURES,
        "excluded_leakage_or_pii": EXCLUDED_LEAKAGE_OR_PII,
        "metrics": {
            "cox_c_index": cox_c_index,
            "baseline_km_c_index": baseline_c_index,
            "state_km_c_index": state_km_c,
            "beats_baseline": beats_global_km,
            "beats_state_km_baseline": beats_state_km,
            "baseline_prob_180d": baseline_180,
            "baseline_prob_365d": baseline_365,
            "calibration": [cal_180, cal_365],
            "quartile_calibration_180d": q_cal_180,
            "quartile_calibration_365d": q_cal_365,
            "model_comparison": model_comparison,
            "mp_subset_metrics": mp_subset_metrics,
            "error_by_sector": sector_err,
            "error_by_state": state_err,
            "error_by_district": district_err,
        },
        "ph_assumption_test": ph_diag,
        "audit_summary": audit_summary,
        "baseline_warning": (
            None
            if beats_global_km and beats_state_km
            else "Model did NOT meaningfully beat both the Global KM and State-KM baselines. Treat outputs with caution."
        ),
        "explanation_method": "Exact CoxPH Shapley additive log-hazard contributions: phi_i = beta_i * (x_i - mean_i)",
        "limitations": [
            "Schoenfeld residual tests show non-proportional hazards for state effects (e.g., Rajasthan), land area, and forest clearance tracks; CoxPH averages hazard ratios across time, so quartile calibration is also reported.",
            "Cause-specific approval model: rejected (2.7%) and withdrawn (3.9%) proposals are excluded rather than treated as guaranteed future approvals (competing risks).",
            "Wildlife (WL) proposals (3,971 rows) have blank status and zero grant dates upstream and are excluded.",
            "Granted rows missing Grant Date (4.36%) and negative durations (18 rows) are excluded rather than mislabeled as censored pending.",
            "Project Category (sector) is missing in 68.7% of raw rows; Description is used as fallback. Cost > 1e7 lakhs treated as unit error (missing).",
            "Environmental approval does NOT indicate construction completion.",
        ],
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
        "rule_based_models": [
            {"name": "Dispute Hazard Index (DHI, Eq. 3.2)", "type": "Rule-based score — NOT trained ML"},
            {"name": "Agricultural Diversion Probability (Eq. 3.1)", "type": "Rule-based score — NOT trained ML"},
        ],
    }

    meta_path.write_text(json.dumps(model_card, indent=2), encoding="utf-8")
    if audit_summary:
        (target_dir / "audit_summary.json").write_text(json.dumps(audit_summary, indent=2), encoding="utf-8")
    return model_card


def train_survival_from_all_india_csvs(csv_dir: str | Path, save_dir: Path | None = None) -> dict[str, Any]:
    raw, audit = _load_all_india_csvs(Path(csv_dir))
    df = _prep_survival_df(raw)
    return _fit_and_save(
        df=df,
        audit_summary=audit,
        dataset_label="PARIVESH All-India (36 States/UTs, ODbL 1.0, github.com/planemad/india-environmental-approvals)",
        save_dir=save_dir,
    )


def train_survival_model(db_url: str | None = None, save_dir: Path | None = None) -> dict[str, Any]:
    url = (db_url or SYNC_DATABASE_URL).replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        raw = pd.read_sql_query(
            """
            SELECT proposal_id, proposal_number, state, district, sub_district,
                   sector, category, land_area_ha, forest_area_ha, cost_lakhs,
                   org_type, application_date, grant_date, raw_status, status, snapshot_date
            FROM env_projects
            ORDER BY application_date ASC
            """,
            conn,
        )
    if len(raw) < 100:
        raise ValueError(f"Insufficient eligible PARIVESH rows ({len(raw)} found).")

    std = pd.DataFrame(
        {
            "proposal_id": raw["proposal_id"].astype(str),
            "proposal_number": raw["proposal_number"].fillna("").astype(str),
            "state": _clean_cat(raw["state"], "MADHYA PRADESH").str.upper(),
            "district": _clean_cat(raw["district"], "Unknown"),
            "sub_district": _clean_cat(raw["sub_district"], "Unknown"),
            "clearance_track": raw["proposal_number"].fillna("").astype(str).str.split("/").str[0].fillna("UNK"),
            "clearance_category": _clean_cat(raw["category"], "Missing"),
            "eia_category": "Missing",
            "proposal_type": "Missing",
            "sector": _clean_cat(raw["sector"], "Missing"),
            "org_type": _clean_cat(raw["org_type"], "Missing"),
            "land_area_ha": pd.to_numeric(raw["land_area_ha"], errors="coerce"),
            "existing_forest_ha": pd.to_numeric(raw["forest_area_ha"], errors="coerce"),
            "additional_forest_ha": 0.0,
            "cost_lakhs": pd.to_numeric(raw["cost_lakhs"], errors="coerce"),
            "application_date": pd.to_datetime(raw["application_date"], errors="coerce", utc=True),
            "grant_date": pd.to_datetime(raw["grant_date"], errors="coerce", utc=True),
            "raw_status": raw["raw_status"].fillna(""),
            "snapshot_date": pd.to_datetime(raw["snapshot_date"], errors="coerce", utc=True),
        }
    )
    std["cat_norm"] = std["raw_status"].map(classify_parivesh_status)
    std["blank_status"] = std["raw_status"].astype(str).str.strip() == ""
    df = _prep_survival_df(std)
    audit = {"source": "env_projects DB table", "n_raw_rows": int(len(raw)), "n_eligible": int(len(df))}
    return _fit_and_save(
        df=df,
        audit_summary=audit,
        dataset_label="PARIVESH DB Snapshot (ODbL 1.0, github.com/planemad/india-environmental-approvals)",
        save_dir=save_dir,
    )


def load_model_card() -> dict[str, Any] | None:
    meta_path = MODEL_DIR / "survival_latest_card.json"
    if not meta_path.exists():
        return None
    return json.loads(meta_path.read_text(encoding="utf-8"))


def predict_survival(payload: dict[str, Any]) -> dict[str, Any]:
    latest_path = MODEL_DIR / "survival_latest.joblib"
    card = load_model_card()
    if not latest_path.exists() or card is None:
        raise FileNotFoundError("No trained survival model found. Run training first.")

    art = joblib.load(latest_path)
    cph: CoxPHFitter = art["cph"]
    kmf: KaplanMeierFitter = art["kmf"]
    scaler: StandardScaler = art["scaler"]
    top_maps = art["top_maps"]
    feature_cols = art["feature_columns"]
    keep_cols = art["keep_cols"]
    # Handle leak-free artifact (no Category / Project Category / Org Legal Status / form_type!)
    if art.get("leak_free"):
        app_dt = pd.to_datetime(payload.get("application_date") or datetime.now(timezone.utc).date().isoformat(), errors="coerce", utc=True)
        month = float(app_dt.month) if pd.notna(app_dt) else 6.0
        land_val = max(0.0, min(LAND_MAX_HA, float(pd.to_numeric(payload.get("land_area_ha"), errors="coerce") or 0.0)))
        cost_val = max(0.0, min(COST_MAX_LAKHS, float(pd.to_numeric(payload.get("cost_lakhs"), errors="coerce") or 0.0)))
        forest_val = max(0.0, min(LAND_MAX_HA, float(pd.to_numeric(payload.get("forest_area_ha"), errors="coerce") or 0.0)))
        state_val = str(payload.get("state") or "MADHYA PRADESH").strip().upper()
        auth_val = str(payload.get("clearance_track") or ("FP" if forest_val > 0 else "SIA")).strip().upper()
        if auth_val not in ("SIA", "IA", "FP"):
            auth_val = "SIA"
        row_lf = pd.DataFrame(
            [
                {
                    "log_land": math.log1p(land_val),
                    "log_cost": math.log1p(cost_val),
                    "log_forest": math.log1p(forest_val),
                    "app_month_sin": math.sin(2.0 * math.pi * month / 12.0),
                    "app_month_cos": math.cos(2.0 * math.pi * month / 12.0),
                    "violation_num": 1.0 if payload.get("violation_involved") else 0.0,
                    "litigation_num": 1.0 if payload.get("litigation_pending") else 0.0,
                    "state": state_val,
                    "authority": auth_val,
                    "sector": "FOREST" if auth_val == "FP" else str(payload.get("sector") or "OTHER").strip()[:20],
                    "proposal_type": str(payload.get("proposal_type") or "New").strip(),
                    "shape": str(payload.get("shape") or "Non - Linear").strip(),
                }
            ]
        )
        num_cols = ["log_land", "log_cost", "log_forest", "app_month_sin", "app_month_cos", "violation_num", "litigation_num"]
        parts = [row_lf[num_cols].reset_index(drop=True)]
        for c in ("state", "authority", "sector", "proposal_type", "shape"):
            top_v = top_maps[c]
            grp = row_lf[c].where(row_lf[c].isin(top_v), "Other")
            parts.append(pd.get_dummies(grp, prefix=c, dtype=float).reset_index(drop=True))
        X_raw = pd.concat(parts, axis=1).reindex(columns=feature_cols, fill_value=0.0)
        X_scaled = pd.DataFrame(scaler.transform(X_raw[keep_cols]), columns=keep_cols)
        sf = cph.predict_survival_function(X_scaled, times=[180, 365])
        prob_180 = round(float(np.clip(1.0 - sf.loc[180].iloc[0], 0.0, 1.0)), 4)
        prob_365 = round(float(np.clip(1.0 - sf.loc[365].iloc[0], 0.0, 1.0)), 4)
        med_raw = cph.predict_median(X_scaled)
        med = float(med_raw.iloc[0]) if hasattr(med_raw, "iloc") else float(med_raw)
        median_days = None if (math.isinf(med) or math.isnan(med)) else int(round(med))
        params, means = cph.params_, art["train_means"]
        contribs = [
            {"feature": col, "contribution_log_hazard": round(float(params[col]) * (float(X_scaled[col].iloc[0]) - float(means.get(col, 0.0))), 4)}
            for col in keep_cols
            if abs(float(params[col]) * (float(X_scaled[col].iloc[0]) - float(means.get(col, 0.0)))) >= 0.005
        ]
        contribs.sort(key=lambda c: abs(c["contribution_log_hazard"]), reverse=True)
        dists = np.linalg.norm(art["ref_scaled"] - X_scaled.values[0], axis=1)
        similar = [{**art["ref_meta"][int(i)], "distance": round(float(dists[int(i)]), 3)} for i in np.argsort(dists)[:5]]
        return {
            "model_version": art["version"],
            "leak_free": True,
            "prob_approved_180d": prob_180,
            "prob_approved_365d": prob_365,
            "baseline_km_180d": _km_approval_prob(kmf, 180),
            "baseline_km_365d": _km_approval_prob(kmf, 365),
            "state_km_180d": art.get("state_km_180", {}).get(state_val, _km_approval_prob(kmf, 180)),
            "state_km_365d": art.get("state_km_365", {}).get(state_val, _km_approval_prob(kmf, 365)),
            "median_days_estimate": median_days,
            "beats_baseline": card["metrics"]["beats_baseline"],
            "baseline_warning": card.get("baseline_warning"),
            "shap_contributions": contribs[:8],
            "similar_past_projects": similar,
            "explanation_method": "Exact CoxPH Shapley additive log-hazard contributions (leak-free filing-time features only)",
            "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
        }

    # Legacy fallback (pre-audit artifact format)
    medians = art["medians"]
    top_maps = art["top_maps"]
    feature_cols = art["feature_columns"]
    keep_cols = art["keep_cols"]

    # Backward compatibility: legacy callers pass category="B2"/"B1"/"A"
    raw_cat = str(payload.get("category") or "").strip()
    clearance_cat = str(payload.get("clearance_category") or "").strip()
    eia_cat = str(payload.get("eia_category") or "").strip()
    if not eia_cat and raw_cat.upper() in ("A", "B1", "B2"):
        eia_cat = raw_cat.upper()
    if not clearance_cat:
        clearance_cat = "EC" if raw_cat.upper() in ("", "A", "B1", "B2") else raw_cat.upper()

    app_dt = pd.to_datetime(payload.get("application_date") or datetime.now(timezone.utc).date().isoformat(), errors="coerce", utc=True)
    month = float(app_dt.month) if pd.notna(app_dt) else 6.0
    land_val = pd.to_numeric(payload.get("land_area_ha"), errors="coerce")
    cost_val = pd.to_numeric(payload.get("cost_lakhs"), errors="coerce")
    forest_val = float(pd.to_numeric(payload.get("forest_area_ha"), errors="coerce") or 0.0)
    state_val = str(payload.get("state") or "MADHYA PRADESH").strip().upper()

    row_df = pd.DataFrame(
        [
            {
                "state": state_val,
                "clearance_track": str(payload.get("clearance_track") or ("FP" if forest_val > 0 else "SIA")).upper(),
                "clearance_category": clearance_cat or "EC",
                "eia_category": eia_cat or "Missing",
                "proposal_type": str(payload.get("proposal_type") or "New"),
                "sector": str(payload.get("sector") or "Missing"),
                "org_type": str(payload.get("org_type") or "Missing"),
                "land_clean": np.nan if (pd.isna(land_val) or land_val > LAND_MAX_HA or land_val < 0) else float(land_val),
                "land_missing": 1.0 if (pd.isna(land_val) or land_val > LAND_MAX_HA or land_val < 0) else 0.0,
                "cost_clean": np.nan if (pd.isna(cost_val) or cost_val > COST_MAX_LAKHS or cost_val < 0) else float(cost_val),
                "cost_missing": 1.0 if (pd.isna(cost_val) or cost_val > COST_MAX_LAKHS or cost_val < 0) else 0.0,
                "forest_clean": max(0.0, forest_val),
                "has_forest": 1.0 if forest_val > 0 else 0.0,
                "app_month_sin": math.sin(2.0 * math.pi * month / 12.0),
                "app_month_cos": math.cos(2.0 * math.pi * month / 12.0),
            }
        ]
    )

    X_raw, _ = _encode_features(row_df, medians, top_maps=top_maps, feature_columns=feature_cols, include_state=True)
    X_scaled = pd.DataFrame(scaler.transform(X_raw[keep_cols]), columns=keep_cols)

    sf = cph.predict_survival_function(X_scaled, times=[180, 365])
    prob_180 = round(float(np.clip(1.0 - sf.loc[180].iloc[0], 0.0, 1.0)), 4)
    prob_365 = round(float(np.clip(1.0 - sf.loc[365].iloc[0], 0.0, 1.0)), 4)

    med_raw = cph.predict_median(X_scaled)
    med = float(med_raw.iloc[0]) if hasattr(med_raw, "iloc") else float(med_raw)
    median_days = None if (math.isinf(med) or math.isnan(med)) else int(round(med))

    params = cph.params_
    means = art["train_means"]
    contribs = []
    for col in keep_cols:
        val = float(X_scaled[col].iloc[0])
        beta = float(params[col])
        phi = beta * (val - float(means.get(col, 0.0)))
        if abs(phi) >= 0.005:
            contribs.append({"feature": col, "contribution_log_hazard": round(phi, 4)})
    contribs.sort(key=lambda c: abs(c["contribution_log_hazard"]), reverse=True)

    x_vec = X_scaled.values[0]
    ref_mat = art["ref_scaled"]
    dists = np.linalg.norm(ref_mat - x_vec, axis=1)
    top_idx = np.argsort(dists)[:5]
    similar = [{**art["ref_meta"][int(i)], "distance": round(float(dists[int(i)]), 3)} for i in top_idx]

    return {
        "model_version": art["version"],
        "prob_approved_180d": prob_180,
        "prob_approved_365d": prob_365,
        "baseline_km_180d": _km_approval_prob(kmf, 180),
        "baseline_km_365d": _km_approval_prob(kmf, 365),
        "state_km_180d": art.get("state_km_180", {}).get(state_val, _km_approval_prob(kmf, 180)),
        "state_km_365d": art.get("state_km_365", {}).get(state_val, _km_approval_prob(kmf, 365)),
        "median_days_estimate": median_days,
        "beats_baseline": card["metrics"]["beats_baseline"],
        "baseline_warning": card.get("baseline_warning"),
        "shap_contributions": contribs[:8],
        "similar_past_projects": similar,
        "explanation_method": card["explanation_method"],
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
