"""Integration tests for Phase E Survival ML Model (No leakage, temporal split, RBAC retrain)."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.survival_model import APPLICATION_TIME_FEATURES, EXCLUDED_LEAKAGE_OR_PII

client = TestClient(app)


def _login(email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_no_leakage_or_pii_in_features() -> None:
    overlap = set(APPLICATION_TIME_FEATURES) & set(EXCLUDED_LEAKAGE_OR_PII)
    assert not overlap
    assert "organization_name" not in APPLICATION_TIME_FEATURES
    assert "grant_date" not in APPLICATION_TIME_FEATURES


def test_model_card_and_rule_based_disclaimers() -> None:
    res = client.get("/api/v1/models/survival/card")
    assert res.status_code == 200
    body = res.json()
    assert any("NOT trained ML" in m["type"] for m in body["rule_based_models"])
    if body.get("trained"):
        assert "cox_c_index" in body["metrics"]
        assert "baseline_km_c_index" in body["metrics"]
        assert len(body["metrics"]["calibration"]) == 2


def test_non_admin_cannot_retrain_survival_model() -> None:
    res = client.post("/api/v1/models/survival/retrain", headers=_login("public@demo.in"))
    assert res.status_code == 403


def test_survival_predict_bounds_and_shap() -> None:
    res = client.post(
        "/api/v1/models/survival/predict",
        headers=_login("policy@demo.in"),
        json={
            "sector": "Mining of minerals",
            "category": "B2",
            "land_area_ha": 2.0,
            "forest_area_ha": 0.0,
            "cost_lakhs": 80.0,
            "district": "Indore",
            "org_type": "Private Limited",
        },
    )
    assert res.status_code in (200, 404)
    if res.status_code == 200:
        body = res.json()
        assert 0.0 <= body["prob_approved_180d"] <= 1.0
        assert 0.0 <= body["prob_approved_365d"] <= 1.0
        assert body["prob_approved_365d"] >= body["prob_approved_180d"]
        assert "human_review_disclaimer" in body
        assert isinstance(body["shap_contributions"], list)
        assert isinstance(body["similar_past_projects"], list)
