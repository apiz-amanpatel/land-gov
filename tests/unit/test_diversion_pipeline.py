"""Unit tests for the Indore diversion ML feature enrichment & training pipeline."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.scripts.enrich_diversion_features import (
    compute_rainfall_anomaly_from_climate_csv,
    join_circle_rates,
)
from app.scripts.train_diversion_ml import FEATURES, TARGET, train


def test_join_circle_rates_defaults_to_zero_when_missing() -> None:
    df = pd.DataFrame({"lat": [22.64, 22.65], "lon": [75.80, 75.81]})
    series, source = join_circle_rates(df, None)
    assert list(series) == [0.0, 0.0]
    assert source == "NOT_PROVIDED_DEFAULT_ZERO"


def test_join_circle_rates_matches_within_radius(tmp_path: Path) -> None:
    cr_path = tmp_path / "circle_rates.csv"
    pd.DataFrame(
        [
            {"village": "Rau", "lat": 22.64, "lon": 75.80, "circle_rate_var_pct": 18.5},
            {"village": "Far", "lat": 23.50, "lon": 76.90, "circle_rate_var_pct": 40.0},
        ]
    ).to_csv(cr_path, index=False)

    df = pd.DataFrame({"lat": [22.641, 22.80], "lon": [75.801, 75.95]})
    series, source = join_circle_rates(df, cr_path, max_match_km=5.0)
    assert series.iloc[0] == pytest.approx(18.5)
    assert series.iloc[1] == 0.0
    assert source == "MP_IGR_MATCHED_1_OF_2"


def test_rainfall_anomaly_computation(tmp_path: Path) -> None:
    clim_path = tmp_path / "climate.csv"
    pd.DataFrame(
        [
            {"time": "2023-07-01", "precipitation_sum": 100.0},
            {"time": "2024-07-01", "precipitation_sum": 120.0},
            {"time": "2025-07-01", "precipitation_sum": 140.0},
        ]
    ).to_csv(clim_path, index=False)
    anom = compute_rainfall_anomaly_from_climate_csv(clim_path, target_year=2025)
    assert anom == pytest.approx(30.0)


def test_train_diversion_ml_guards_small_and_writes_temp_card(tmp_path: Path) -> None:
    # Small dataset rejected
    small_csv = tmp_path / "small.csv"
    pd.DataFrame({**{f: [0.1] * 10 for f in FEATURES}, TARGET: [0, 1] * 5}).to_csv(
        small_csv, index=False
    )
    with pytest.raises(ValueError, match="at least 50"):
        train(small_csv, tmp_path / "models")

    # Single-class dataset rejected
    one_class_csv = tmp_path / "one_class.csv"
    pd.DataFrame({**{f: [0.1] * 60 for f in FEATURES}, TARGET: [0] * 60}).to_csv(
        one_class_csv, index=False
    )
    with pytest.raises(ValueError, match="both classes"):
        train(one_class_csv, tmp_path / "models")

    # Valid pipeline test strictly inside tmp_path (never writes to backend/models/)
    rng = np.random.default_rng(0)
    n = 120
    ndvi = rng.normal(0.0, 0.2, n)
    dist = rng.uniform(0.2, 8.0, n)
    logits = 4.0 * ndvi - 0.5 * dist + 1.0
    labels = (logits > np.median(logits)).astype(int)
    valid_csv = tmp_path / "valid.csv"
    pd.DataFrame(
        {
            "ndvi_degradation": ndvi,
            "dist_infra_km": dist,
            "circle_rate_var_pct": np.zeros(n),
            "canal_irrigation": rng.integers(0, 2, n).astype(float),
            "slope_deg": rng.uniform(0.0, 10.0, n),
            "rainfall_anomaly_mm": np.full(n, 25.0),
            "circle_rate_source": ["NOT_PROVIDED_DEFAULT_ZERO"] * n,
            "rainfall_source": ["GEE_CHIRPS_V3"] * n,
            TARGET: labels,
        }
    ).to_csv(valid_csv, index=False)

    out_dir = tmp_path / "models"
    card = train(valid_csv, out_dir)
    assert (out_dir / "diversion_ml_latest.joblib").exists()
    assert (out_dir / "diversion_ml_card.json").exists()
    assert card["advisory_only"] is True
    assert "circle_rate_var_pct" in card["constant_features"]
    assert 0.0 <= card["metrics"]["roc_auc"] <= 1.0
    assert "permutation_importance_roc_auc" in card["metrics"]
