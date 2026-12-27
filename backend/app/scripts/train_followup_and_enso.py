"""Train Model 5 (Dedicated Follow-Up Forms Survival: Form-4/6/7/13) and re-evaluate Model 4 with NOAA ENSO/ONI."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter
from lifelines.utils import concordance_index
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.scripts.train_all_models import _build_discrete_time_rows, _load_full_parivesh
from app.services.survival_model import DEFAULT_MODEL_DIR, HUMAN_REVIEW_DISCLAIMER

FOLLOWUP_FORMS = ["Transfer_Form7", "Amendment_Form4", "Extension_Form6", "Corrigendum_Form13"]


def _parse_noaa_monthly(path: Path) -> pd.DataFrame:
    """Parse NOAA PSL standard monthly table format (year followed by 12 monthly values)."""
    rows = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split()
        if len(parts) < 13:
            continue
        try:
            year = int(parts[0])
        except ValueError:
            continue
        if not (1950 <= year <= 2030):
            continue
        for m_idx in range(12):
            try:
                val = float(parts[1 + m_idx])
            except ValueError:
                val = np.nan
            if val <= -90.0:  # NOAA sentinel (-99.9 / -99.99)
                val = np.nan
            rows.append((year, m_idx + 1, val))
    return pd.DataFrame(rows, columns=["year", "month", "val"])


def train_followup_survival(df_all: pd.DataFrame, out_dir: Path) -> dict:
    keep = (
        df_all["form_type"].isin(FOLLOWUP_FORMS)
        & df_all["application_date"].notna()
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

    med_land = float(tr["land_clean"].median())
    med_cost = float(tr["cost_clean"].median())
    for d in (tr, te):
        d["log_land"] = np.log1p(d["land_clean"].fillna(med_land))
        d["log_cost"] = np.log1p(d["cost_clean"].fillna(med_cost))
        d["log_emp_const"] = np.log1p(d["emp_const_clean"])
        d["log_emp_oper"] = np.log1p(d["emp_oper_clean"])

    num_cols = ["log_land", "log_cost", "land_missing", "cost_missing", "violation_involved", "litigation_pending", "gov_restriction", "log_emp_const", "log_emp_oper", "app_month_sin", "app_month_cos"]
    cat_cols = ["form_type", "state", "clearance_track", "eia_category", "org_type"]

    # Finer fast-track bins suited to administrative follow-up workflows
    bins = [(1, 30), (31, 60), (61, 90), (91, 120), (121, 180), (181, 270), (271, 365)]
    X_dt, y_dt = _build_discrete_time_rows(tr, bins, cat_cols, num_cols)

    ohe = OneHotEncoder(handle_unknown="ignore", min_frequency=15, sparse_output=False)
    pre = ColumnTransformer([("cat", ohe, cat_cols), ("num", "passthrough", num_cols + ["period_idx"])])
    X_enc = pre.fit_transform(X_dt)

    hgb = HistGradientBoostingClassifier(
        max_iter=180, max_depth=5, learning_rate=0.05, min_samples_leaf=30, l2_regularization=1.5, random_state=42
    )
    hgb.fit(X_enc, y_dt)

    surv_mat = np.ones((len(te), len(bins)))
    base_te = te[cat_cols + num_cols].reset_index(drop=True)
    for b_idx in range(len(bins)):
        tmp = base_te.copy()
        tmp["period_idx"] = float(b_idx)
        h_prob = hgb.predict_proba(pre.transform(tmp))[:, 1]
        prev = surv_mat[:, b_idx - 1] if b_idx > 0 else 1.0
        surv_mat[:, b_idx] = prev * (1.0 - h_prob)

    p90 = np.clip(1.0 - surv_mat[:, 2], 0.0, 1.0)
    p180 = np.clip(1.0 - surv_mat[:, 4], 0.0, 1.0)
    p365 = np.clip(1.0 - surv_mat[:, 6], 0.0, 1.0)

    c_180 = round(float(concordance_index(te["duration_days"], -p180, te["event"])), 4)
    km_te = KaplanMeierFitter().fit(te["duration_days"], event_observed=te["event"])
    obs_90 = 1.0 - float(km_te.predict(90))
    obs_180 = 1.0 - float(km_te.predict(180))
    obs_365 = 1.0 - float(km_te.predict(365))

    # Load previous pooled HGB errors for direct apples-to-apples comparison
    prev_errs = {}
    prev_card_path = out_dir / "survival_hgb_card.json"
    if prev_card_path.exists():
        pc = json.loads(prev_card_path.read_text(encoding="utf-8"))
        for row in pc.get("error_by_form_type", []):
            prev_errs[row["form_type"]] = row["hgb_err"]

    per_form = []
    for ft, g in te.groupby("form_type"):
        idx = g.index.values
        km_g = KaplanMeierFitter().fit(g["duration_days"], event_observed=g["event"])
        ob = 1.0 - float(km_g.predict(180))
        pr = float(p180[idx].mean())
        err = round(abs(pr - ob), 4)
        per_form.append(
            {
                "form_type": ft,
                "n": int(len(g)),
                "obs_180d": round(ob, 4),
                "dedicated_pred_180d": round(pr, 4),
                "dedicated_err_180d": err,
                "pooled_hgb_err_180d": prev_errs.get(ft),
                "improved_vs_pooled": bool(prev_errs.get(ft) is not None and err < prev_errs[ft]),
            }
        )
    per_form.sort(key=lambda x: x["n"], reverse=True)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    joblib.dump(
        {"version": version, "pre": pre, "hgb": hgb, "bins": bins, "cat_cols": cat_cols, "num_cols": num_cols, "medians": {"land_clean": med_land, "cost_clean": med_cost}},
        out_dir / "survival_followup.joblib",
        compress=3,
    )

    card = {
        "model_name": "PARIVESH Follow-Up Administrative Forms Survival Model (Form-4/6/7/13)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "forms_covered": FOLLOWUP_FORMS,
        "n_total": int(len(df)),
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "bins_days": bins,
        "metrics": {
            "c_index_180d": c_180,
            "calibration": [
                {"horizon_days": 90, "predicted": round(float(p90.mean()), 4), "observed_km": round(obs_90, 4), "abs_error": round(abs(float(p90.mean()) - obs_90), 4)},
                {"horizon_days": 180, "predicted": round(float(p180.mean()), 4), "observed_km": round(obs_180, 4), "abs_error": round(abs(float(p180.mean()) - obs_180), 4)},
                {"horizon_days": 365, "predicted": round(float(p365.mean()), 4), "observed_km": round(obs_365, 4), "abs_error": round(abs(float(p365.mean()) - obs_365), 4)},
            ],
            "per_form_comparison": per_form,
        },
        "human_review_disclaimer": HUMAN_REVIEW_DISCLAIMER,
    }
    (out_dir / "survival_followup_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


def retrain_climate_with_enso(climate_csv: Path, oni_path: Path, nino34_path: Path, out_dir: Path) -> dict:
    df = pd.read_csv(climate_csv)
    df["time"] = pd.to_datetime(df["time"])
    df["year"] = df["time"].dt.year
    df["month"] = df["time"].dt.month
    df["water_balance"] = df["precipitation_sum"] - df["et0_fao_evapotranspiration"]
    df["heatwave_day"] = (df["temperature_2m_max"] >= 40.0).astype(int)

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
        )
        .sort_values(["year", "month"])
        .reset_index(drop=True)
    )

    oni = _parse_noaa_monthly(oni_path).rename(columns={"val": "oni"})
    nino = _parse_noaa_monthly(nino34_path).rename(columns={"val": "nino34"})
    m = m.merge(oni, on=["year", "month"], how="left").merge(nino, on=["year", "month"], how="left")
    m["oni"] = m["oni"].ffill().fillna(0.0)
    m["nino34"] = m["nino34"].ffill().fillna(0.0)
    m["oni_lag3"] = m["oni"].shift(3)
    m["nino34_lag3"] = m["nino34"].shift(3)
    m["nino34_trend3"] = m["nino34"] - m["nino34_lag3"]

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

    tr = m[m["target_year_next"] <= 2018].copy()
    te = m[m["target_year_next"] >= 2019].copy()

    clim_wb = tr.groupby("target_month_next")["target_wb_next"].mean().to_dict()
    clim_rain = tr.groupby("target_month_next")["target_rain_next"].mean().to_dict()
    base_wb = te["target_month_next"].map(clim_wb).values
    base_rain = te["target_month_next"].map(clim_rain).values

    feat_cols = [
        "tmax_mean", "tmin_mean", "rain_mm", "et0_mm", "rh_mean",
        "water_balance_mm", "wb_lag1", "wb_roll3", "rain_roll3",
        "oni", "oni_lag3", "nino34", "nino34_lag3", "nino34_trend3",
        "next_m_sin", "next_m_cos",
    ]
    # Also test anomaly-residual prediction (predict deviation from monthly climatology!)
    tr_wb_anom = tr["target_wb_next"].values - tr["target_month_next"].map(clim_wb).values
    tr_rain_anom = tr["target_rain_next"].values - tr["target_month_next"].map(clim_rain).values

    wb_anom_model = Pipeline([("sc", StandardScaler()), ("reg", Ridge(alpha=50.0))]).fit(tr[feat_cols], tr_wb_anom)
    rain_anom_model = Pipeline([("sc", StandardScaler()), ("reg", Ridge(alpha=80.0))]).fit(tr[feat_cols], tr_rain_anom)

    pred_wb = base_wb + wb_anom_model.predict(te[feat_cols])
    pred_rain = np.clip(base_rain + rain_anom_model.predict(te[feat_cols]), 0.0, None)

    wb_mae = float(mean_absolute_error(te["target_wb_next"], pred_wb))
    wb_base_mae = float(mean_absolute_error(te["target_wb_next"], base_wb))
    rain_mae = float(mean_absolute_error(te["target_rain_next"], pred_rain))
    rain_base_mae = float(mean_absolute_error(te["target_rain_next"], base_rain))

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
        {"version": version, "wb_anom_model": wb_anom_model, "rain_anom_model": rain_anom_model, "feat_cols": feat_cols, "clim_wb": clim_wb, "clim_rain": clim_rain, "monthly_normals": monthly_normals},
        out_dir / "indore_climate_model.joblib",
        compress=3,
    )

    card = {
        "model_name": "Indore 35-Year Climate Normals & ENSO-Anomaly Model (Open-Meteo ERA5 + NOAA ONI/Niño3.4)",
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": "Open-Meteo ERA5 Indore (1991-2025, CC-BY-4.0) + NOAA PSL ONI & Niño 3.4 Indices",
        "n_daily_rows": int(len(df)),
        "n_train_months": int(len(tr)),
        "n_test_months": int(len(te)),
        "test_years": [int(te["target_year_next"].min()), int(te["target_year_next"].max())],
        "metrics": {
            "water_balance_next_month": {
                "enso_ridge_mae_mm": round(wb_mae, 2),
                "climatology_mae_mm": round(wb_base_mae, 2),
                "enso_ridge_r2": round(float(r2_score(te["target_wb_next"], pred_wb)), 4),
                "climatology_r2": round(float(r2_score(te["target_wb_next"], base_wb)), 4),
                "beats_climatology": bool(wb_mae < wb_base_mae),
            },
            "rainfall_next_month": {
                "enso_ridge_mae_mm": round(rain_mae, 2),
                "climatology_mae_mm": round(rain_base_mae, 2),
                "enso_ridge_rmse_mm": round(float(root_mean_squared_error(te["target_rain_next"], pred_rain)), 2),
                "climatology_rmse_mm": round(float(root_mean_squared_error(te["target_rain_next"], base_rain)), 2),
                "beats_climatology": bool(rain_mae < rain_base_mae),
            },
        },
        "monthly_normals": {str(k): v for k, v in monthly_normals.items()},
        "warning": (
            "Anomaly-residual Ridge with lagged NOAA ONI & Niño 3.4 tested honestly against 1991-2018 monthly climatology. "
            "Whenever beats_climatology is false, display the validated monthly normals instead of point forecasts."
        ),
    }
    (out_dir / "indore_climate_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card


if __name__ == "__main__":
    out = Path(DEFAULT_MODEL_DIR)
    print("Loading all-India PARIVESH CSVs...")
    df_all = _load_full_parivesh(Path("/tmp/parivesh_audit/parivesh_all"))
    print("\n[Model 5] Training Follow-Up Forms Survival Model (Form-4/6/7/13)...")
    f_card = train_followup_survival(df_all, out)
    print(json.dumps(f_card["metrics"], indent=2))

    print("\n[Model 4 v2] Re-training Indore Climate Anomaly Model with NOAA ONI & Niño 3.4...")
    c_card = retrain_climate_with_enso(
        Path("/tmp/parivesh_audit/indore_climate_1991_2025.csv"),
        Path("/tmp/parivesh_audit/noaa_oni.txt"),
        Path("/tmp/parivesh_audit/noaa_nino34.txt"),
        out,
    )
    print(json.dumps(c_card["metrics"], indent=2))
