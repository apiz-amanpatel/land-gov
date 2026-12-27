"""Unit tests verifying all 5 committed ML model artifacts & honest baseline checks."""

import json

from fastapi.testclient import TestClient

from app.main import app
from app.services.survival_model import DEFAULT_MODEL_DIR

client = TestClient(app)


def test_all_five_model_artifacts_committed() -> None:
    expected = [
        "survival_latest.joblib",
        "survival_latest_card.json",
        "survival_hgb_latest.joblib",
        "survival_hgb_card.json",
        "survival_followup.joblib",
        "survival_followup_card.json",
        "outcome_screening.joblib",
        "outcome_screening_card.json",
        "anomaly_detector.joblib",
        "anomaly_detector_card.json",
        "indore_climate_model.joblib",
        "indore_climate_card.json",
    ]
    for fname in expected:
        assert (DEFAULT_MODEL_DIR / fname).exists(), f"Missing {fname}"


def test_registry_endpoint_lists_all_models() -> None:
    res = client.get("/api/v1/models/registry")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 6
    assert all(m["available"] for m in body["models"])
    assert any("NOT trained ML" in r["type"] for r in body["rule_based_models"])


def test_hgb_beats_cox_v1_and_outcome_beats_baseline() -> None:
    hgb = json.loads((DEFAULT_MODEL_DIR / "survival_hgb_card.json").read_text(encoding="utf-8"))
    assert hgb["comparison"]["hgb_beats_cox_v1"] is True
    assert hgb["comparison"]["hgb_discrete_c_index_180d"] > 0.77

    out = json.loads((DEFAULT_MODEL_DIR / "outcome_screening_card.json").read_text(encoding="utf-8"))
    assert out["metrics"]["beats_baseline_log_loss"] is True
    assert out["metrics"]["per_class"]["withdrawn"]["pr_auc_lift_vs_random"] > 3.0
    assert out["metrics"]["per_class"]["rejected"]["pr_auc_lift_vs_random"] > 3.0


def test_anomaly_and_climate_endpoints() -> None:
    token = client.post("/api/v1/auth/login", json={"email": "policy@demo.in", "password": "Demo@12345"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}

    # Extreme Rupee-vs-Lakh unit error must be caught by combined rules + IF
    an = client.post("/api/v1/models/anomaly/score", headers=hdr, json={"land_area_ha": 5.0, "cost_lakhs": 5e8})
    assert an.status_code == 200
    assert an.json()["is_anomaly"] is True
    assert "cost_above_1e7_lakhs_unit_error" in an.json()["rule_flags"]

    # Outcome probabilities sum to 1
    oc = client.post("/api/v1/models/outcome/predict", headers=hdr, json={"state": "MADHYA PRADESH", "land_area_ha": 2.5, "cost_lakhs": 100.0})
    assert oc.status_code == 200
    probs = oc.json()["probabilities"]
    assert abs(sum(probs.values()) - 1.0) < 0.01

    # Public Indore 35-year climate normals
    cl = client.get("/api/v1/models/climate/normals")
    assert cl.status_code == 200
    assert cl.json()["n_daily_rows"] == 12784
    assert len(cl.json()["monthly_normals"]) == 12
    assert cl.json()["metrics"]["water_balance_next_month"]["beats_climatology"] is True
    assert cl.json()["metrics"]["rainfall_next_month"]["beats_climatology"] is True
