"""Phase E: Time-to-Approval Survival Analysis (CoxPH vs Kaplan-Meier Baseline).

Rules:
- Handles right-censored pending/ToR proposals correctly (never drops them or fakes labels).
- Uses ONLY application-time features (zero post-decision leakage, zero personal/company names).
- Temporal split (oldest 80% train, newest 20% test).
- Compares CoxPH C-index against global Kaplan-Meier baseline (0.500); flags honestly if it fails to beat it.
- Exact additive log-hazard contributions (Shapley values for linear CoxPH): phi_i = beta_i * (x_i - mean_i).
- Saves versioned joblib artifacts + JSON Model Card metadata.
"""

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import psycopg
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.utils import concordance_index
from sklearn.preprocessing import StandardScaler

SYNC_DATABASE_URL = os.environ.get(
    "SYNC_DATABASE_URL",
    "postgresql://landgov:change-me-local@db:5432/landgov",
).replace("postgresql+psycopg://", "postgresql://")

MODEL_DIR = Path(os.environ.get("MODEL_DIR", "/data/uploads/models"))

APPLICATION_TIME_FEATURES = [
    "sector",
    "category",
    "land_area_ha",
    "forest_area_ha",
    "cost_lakhs",
    "sub_district",
    "district",
    "org_type",
    "application_date",
]

EXCLUDED_LEAKAGE_OR_PII = [
    "grant_date",
    "raw_status",
    "status",
    "project_name",
    "proposal_url",
    "organization_name",
    "organization_street",
    "applicant_city",
]

HUMAN_REVIEW_DISCLAIMER = (
    "Advisory Decision Support Only: Time-to-approval probabilities are statistical "
    "estimates from historical PARIVESH records (ODbL 1.0) and do not predict or dictate "
    "individual regulatory decisions. Mandatory human review applies."
)


def _prep_dataframe(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["application_date"] = pd.to_datetime(df["application_date"], errors="coerce")
    df["grant_date"] = pd.to_datetime(df["grant_date"], errors="coerce")
    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"], errors="coerce")

    df = df[df["application_date"].notna()].copy()
    df = df[df["status"].isin(["APPROVED", "PENDING", "TOR_ONLY"])].copy()

    # Right-censored event & duration
    is_approved = (df["status"] == "APPROVED") & df["grant_date"].notna()
    end_date = df["grant_date"].where(is_approved, df["snapshot_date"])
    df["duration_days"] = (end_date - df["application_date"]).dt.days
    df = df[df["duration_days"].notna() & (df["duration_days"] >= 1) & (df["duration_days"] <= 3650)].copy()
    df["event"] = is_approved.loc[df.index].astype(int)

    # Strict application-time numeric transforms
    df["log_land_area_ha"] = np.log1p(pd.to_numeric(df["land_area_ha"], errors="coerce").fillna(0.0).clip(lower=0.0))
    df["log_forest_area_ha"] = np.log1p(pd.to_numeric(df["forest_area_ha"], errors="coerce").fillna(0.0).clip(lower=0.0))
    df["log_cost_lakhs"] = np.log1p(pd.to_numeric(df["cost_lakhs"], errors="coerce").fillna(0.0).clip(lower=0.0))
    df["app_year"] = df["application_date"].dt.year.astype(float)
    df["app_month"] = df["application_date"].dt.month.astype(float)

    for col in ("sector", "category", "sub_district", "district", "org_type"):
        df[col] = df[col].fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    return df


def _encode_features(
    df: pd.DataFrame,
    top_maps: dict[str, list[str]] | None = None,
    feature_columns: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    cats = ["sector", "category", "district", "org_type"]
    chosen_maps: dict[str, list[str]] = {}
    parts = [df[["log_land_area_ha", "log_forest_area_ha", "log_cost_lakhs", "app_year", "app_month"]].reset_index(drop=True)]

    for col in cats:
        if top_maps is None:
            top_vals = df[col].value_counts().head(8).index.tolist()
            chosen_maps[col] = top_vals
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


def _km_approval_prob(kmf: KaplanMeierFitter, horizon_days: float) -> float:
    surv = float(kmf.predict(horizon_days))
    return round(max(0.0, min(1.0, 1.0 - surv)), 4)


def _calibration_at_horizon(
    df_test: pd.DataFrame, pred_probs: np.ndarray, horizon: int
) -> dict[str, Any]:
    kmf_obs = KaplanMeierFitter()
    kmf_obs.fit(df_test["duration_days"], event_observed=df_test["event"])
    obs_prob = _km_approval_prob(kmf_obs, horizon)
    mean_pred = round(float(np.mean(pred_probs)), 4)
    return {
        "horizon_days": horizon,
        "mean_predicted_prob": mean_pred,
        "observed_km_prob": obs_prob,
        "abs_calibration_error": round(abs(mean_pred - obs_prob), 4),
    }


def _group_errors(
    df_test: pd.DataFrame, pred_180: np.ndarray, group_col: str, min_n: int = 15
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    temp = df_test.copy()
    temp["pred_180"] = pred_180
    for grp, gdf in temp.groupby(group_col):
        if len(gdf) < min_n:
            continue
        kmf_g = KaplanMeierFitter()
        kmf_g.fit(gdf["duration_days"], event_observed=gdf["event"])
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
    return out[:10]


def train_survival_model(db_url: str | None = None) -> dict[str, Any]:
    url = (db_url or SYNC_DATABASE_URL).replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        raw = pd.read_sql_query(
            """
            SELECT proposal_id, sector, category, sub_district, district,
                   land_area_ha, forest_area_ha, cost_lakhs, org_type,
                   application_date, grant_date, status, snapshot_date
            FROM env_projects
            ORDER BY application_date ASC
            """,
            conn,
        )

    df = _prep_dataframe(raw)
    if len(df) < 100:
        raise ValueError(f"Insufficient eligible PARIVESH rows for survival analysis ({len(df)} found).")

    # Temporal split: oldest 80% train, newest 20% test
    df = df.sort_values("application_date").reset_index(drop=True)
    split_idx = int(len(df) * 0.80)
    df_train = df.iloc[:split_idx].reset_index(drop=True)
    df_test = df.iloc[split_idx:].reset_index(drop=True)

    X_train_raw, top_maps = _encode_features(df_train)
    feature_cols = list(X_train_raw.columns)
    X_test_raw, _ = _encode_features(df_test, top_maps=top_maps, feature_columns=feature_cols)

    # Drop zero-variance columns
    std = X_train_raw.std()
    keep_cols = [c for c in feature_cols if float(std[c]) > 1e-8]
    X_train_raw = X_train_raw[keep_cols]
    X_test_raw = X_test_raw[keep_cols]

    scaler = StandardScaler()
    X_train_scaled = pd.DataFrame(scaler.fit_transform(X_train_raw), columns=keep_cols)
    X_test_scaled = pd.DataFrame(scaler.transform(X_test_raw), columns=keep_cols)

    train_cox = X_train_scaled.copy()
    train_cox["duration_days"] = df_train["duration_days"].values
    train_cox["event"] = df_train["event"].values

    # Global Kaplan-Meier Baseline
    kmf = KaplanMeierFitter()
    kmf.fit(df_train["duration_days"], event_observed=df_train["event"])
    baseline_c_index = 0.5000
    baseline_180 = _km_approval_prob(kmf, 180)
    baseline_365 = _km_approval_prob(kmf, 365)

    # Cox Proportional Hazards Model (penalized for stability across correlated indicators)
    cph = CoxPHFitter(penalizer=0.1)
    cph.fit(train_cox, duration_col="duration_days", event_col="event")

    partial_hazards = cph.predict_partial_hazard(X_test_scaled).values.ravel()
    cox_c_index = round(
        float(
            concordance_index(
                df_test["duration_days"].values,
                -partial_hazards,  # Higher hazard => shorter time to approval
                df_test["event"].values,
            )
        ),
        4,
    )

    sf_test = cph.predict_survival_function(X_test_scaled, times=[180, 365])
    pred_180 = np.clip(1.0 - sf_test.loc[180].values, 0.0, 1.0)
    pred_365 = np.clip(1.0 - sf_test.loc[365].values, 0.0, 1.0)

    beats_baseline = bool(cox_c_index > baseline_c_index + 0.01)

    cal_180 = _calibration_at_horizon(df_test, pred_180, 180)
    cal_365 = _calibration_at_horizon(df_test, pred_365, 365)
    sector_err = _group_errors(df_test, pred_180, "sector")
    district_err = _group_errors(df_test, pred_180, "district")

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    artifact_path = MODEL_DIR / f"survival_{version}.joblib"
    latest_path = MODEL_DIR / "survival_latest.joblib"
    meta_path = MODEL_DIR / "survival_latest_card.json"

    # Compact reference pool for similar past projects (no PII / no company names!)
    ref_sample = df_train.tail(min(800, len(df_train))).copy()
    X_ref_raw, _ = _encode_features(ref_sample, top_maps=top_maps, feature_columns=feature_cols)
    X_ref_scaled = scaler.transform(X_ref_raw[keep_cols])
    ref_meta = [
        {
            "proposal_id": str(r["proposal_id"]),
            "sector": str(r["sector"]),
            "district": str(r["district"]),
            "sub_district": str(r["sub_district"]),
            "status": str(r["status"]),
            "duration_days": int(r["duration_days"]),
            "land_area_ha": round(float(r["land_area_ha"] or 0), 3),
            "cost_lakhs": round(float(r["cost_lakhs"] or 0), 2),
        }
        for _, r in ref_sample.iterrows()
    ]

    artifact = {
        "version": version,
        "cph": cph,
        "kmf": kmf,
        "scaler": scaler,
        "top_maps": top_maps,
        "feature_columns": feature_cols,
        "keep_cols": keep_cols,
        "train_means": X_train_scaled.mean().to_dict(),
        "ref_scaled": X_ref_scaled.astype(np.float32),
        "ref_meta": ref_meta,
    }
    joblib.dump(artifact, artifact_path)
    joblib.dump(artifact, latest_path)

    model_card = {
        "model_name": "PARIVESH Time-to-Approval Survival Model (Cox Proportional Hazards)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "PARIVESH Madhya Pradesh (ODbL 1.0, github.com/planemad/india-environmental-approvals)",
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
        "split_strategy": "Temporal 80/20 split (oldest applications train, newest test)",
        "features_used": APPLICATION_TIME_FEATURES,
        "excluded_leakage_or_pii": EXCLUDED_LEAKAGE_OR_PII,
        "metrics": {
            "cox_c_index": cox_c_index,
            "baseline_km_c_index": baseline_c_index,
            "beats_baseline": beats_baseline,
            "baseline_prob_180d": baseline_180,
            "baseline_prob_365d": baseline_365,
            "calibration": [cal_180, cal_365],
            "error_by_sector": sector_err,
            "error_by_district": district_err,
        },
        "baseline_warning": (
            None
            if beats_baseline
            else "Model did NOT meaningfully beat the Kaplan-Meier baseline (C-index <= 0.51). Treat outputs with caution."
        ),
        "explanation_method": "Exact CoxPH Shapley additive log-hazard contributions: phi_i = beta_i * (x_i - mean_i)",
        "limitations": [
            "Rejections are too rare to train a reliable approve/reject classifier; this model estimates time to approval with right-censoring.",
            "DELISTED_UNKNOWN proposals are excluded from approval-time fitting.",
            "Environmental approval does NOT indicate construction completion.",
        ],
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
        "rule_based_models": [
            {"name": "Dispute Hazard Index (DHI, Eq. 3.2)", "type": "Rule-based score — NOT trained ML"},
            {"name": "Agricultural Diversion Probability (Eq. 3.1)", "type": "Rule-based score — NOT trained ML"},
        ],
    }

    meta_path.write_text(json.dumps(model_card, indent=2), encoding="utf-8")
    return model_card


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

    app_date = payload.get("application_date") or datetime.now(timezone.utc).date().isoformat()
    row_df = pd.DataFrame(
        [
            {
                "sector": payload.get("sector") or "Unknown",
                "category": payload.get("category") or "Unknown",
                "sub_district": payload.get("sub_district") or "Unknown",
                "district": payload.get("district") or "Indore",
                "org_type": payload.get("org_type") or "Unknown",
                "land_area_ha": payload.get("land_area_ha") or 0.0,
                "forest_area_ha": payload.get("forest_area_ha") or 0.0,
                "cost_lakhs": payload.get("cost_lakhs") or 0.0,
                "application_date": app_date,
                "grant_date": None,
                "snapshot_date": app_date,
                "status": "PENDING",
            }
        ]
    )
    row_df["application_date"] = pd.to_datetime(row_df["application_date"], errors="coerce")
    row_df["log_land_area_ha"] = np.log1p(pd.to_numeric(row_df["land_area_ha"], errors="coerce").fillna(0.0).clip(lower=0.0))
    row_df["log_forest_area_ha"] = np.log1p(pd.to_numeric(row_df["forest_area_ha"], errors="coerce").fillna(0.0).clip(lower=0.0))
    row_df["log_cost_lakhs"] = np.log1p(pd.to_numeric(row_df["cost_lakhs"], errors="coerce").fillna(0.0).clip(lower=0.0))
    row_df["app_year"] = row_df["application_date"].dt.year.fillna(2026).astype(float)
    row_df["app_month"] = row_df["application_date"].dt.month.fillna(1).astype(float)

    X_raw, _ = _encode_features(row_df, top_maps=top_maps, feature_columns=feature_cols)
    X_scaled = pd.DataFrame(scaler.transform(X_raw[keep_cols]), columns=keep_cols)

    sf = cph.predict_survival_function(X_scaled, times=[180, 365])
    prob_180 = round(float(np.clip(1.0 - sf.loc[180].iloc[0], 0.0, 1.0)), 4)
    prob_365 = round(float(np.clip(1.0 - sf.loc[365].iloc[0], 0.0, 1.0)), 4)

    med_raw = cph.predict_median(X_scaled)
    med = float(med_raw.iloc[0]) if hasattr(med_raw, "iloc") else float(med_raw)
    median_days = None if (math.isinf(med) or math.isnan(med)) else int(round(med))

    # Exact linear CoxPH Shapley contributions (positive => faster approval hazard)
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

    # Similar past projects (Euclidean distance in standardized feature space)
    x_vec = X_scaled.values[0]
    ref_mat = art["ref_scaled"]
    dists = np.linalg.norm(ref_mat - x_vec, axis=1)
    top_idx = np.argsort(dists)[:5]
    similar = [
        {**art["ref_meta"][int(i)], "distance": round(float(dists[int(i)]), 3)}
        for i in top_idx
    ]

    return {
        "model_version": art["version"],
        "prob_approved_180d": prob_180,
        "prob_approved_365d": prob_365,
        "baseline_km_180d": _km_approval_prob(kmf, 180),
        "baseline_km_365d": _km_approval_prob(kmf, 365),
        "median_days_estimate": median_days,
        "beats_baseline": card["metrics"]["beats_baseline"],
        "baseline_warning": card.get("baseline_warning"),
        "shap_contributions": contribs[:8],
        "similar_past_projects": similar,
        "explanation_method": card["explanation_method"],
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
