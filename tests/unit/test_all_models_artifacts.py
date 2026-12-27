"""Unit tests verifying all committed leak-free ML model artifacts & honest baseline checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services.survival_model import DEFAULT_MODEL_DIR

client = TestClient(app)


def test_all_leak_free_model_artifacts_committed() -> None:
    expected = [
        "survival_latest.joblib",
        "survival_latest_card.json",
        "outcome_screening.joblib",
        "outcome_screening_card.json",
        "anomaly_detector.joblib",
        "anomaly_detector_card.json",
        "indore_climate_model.joblib",
        "indore_climate_card.json",
    ]
    for fname in expected:
        assert (DEFAULT_MODEL_DIR / fname).exists(), f"Missing {fname}"

    # Ensure leaky HGB/followup artifacts were removed
    for leaky in ("survival_hgb_latest.joblib", "survival_followup.joblib"):
        assert not (DEFAULT_MODEL_DIR / leaky).exists(), f"Leaky artifact still present: {leaky}"

    # Audited ZIP artifacts present
    audited_dir = DEFAULT_MODEL_DIR.parent / "app" / "ml_models"
    for fname in ("rejection.joblib", "sector_tagger.joblib", "approval_rates.json", "model_cards.json"):
        assert (audited_dir / fname).exists(), f"Missing audited artifact {fname}"


def test_registry_endpoint_lists_all_leak_free_models() -> None:
    res = client.get("/api/v1/models/registry")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 5
    assert all(m["available"] for m in body["models"])
    assert any("NOT trained ML" in r["type"] for r in body["rule_based_models"])


def test_anomaly_and_climate_endpoints() -> None:
    token = client.post("/api/v1/auth/login", json={"email": "policy@demo.in", "password": "Demo@12345"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}

    an = client.post("/api/v1/models/anomaly/score", headers=hdr, json={"land_area_ha": 5.0, "cost_lakhs": 5e8})
    assert an.status_code == 200
    assert an.json()["is_anomaly"] is True
    assert "cost_above_1e7_lakhs_unit_error" in an.json()["rule_flags"]

    cl = client.get("/api/v1/models/climate/normals")
    assert cl.status_code == 200
    assert cl.json()["n_daily_rows"] == 12784
    assert len(cl.json()["monthly_normals"]) == 12
    assert cl.json()["metrics"]["water_balance_next_month"]["beats_climatology"] is True
    assert cl.json()["metrics"]["rainfall_next_month"]["beats_climatology"] is True
