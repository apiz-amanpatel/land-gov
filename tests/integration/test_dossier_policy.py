"""Integration tests for Phase 4 Parcel Dossier, Policy Simulation & Corridor Compare."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str = "Demo@12345") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_parcel_dossier_masks_disputes_for_public() -> None:
    resp = client.get("/api/v1/parcels/23000000000001/dossier", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["disputes"]["cases_masked"] is True
    assert body["disputes"]["mask_reason"] == "hidden for your role"
    assert "mp_bhulekh" in body["official_links"]


def test_policy_simulation_blocked_for_public() -> None:
    resp = client.post(
        "/api/v1/simulations/policy",
        json={"village": "Rau", "circle_rate_multiplier": 1.2, "compensation_multiplier": 2.0},
        headers=_login("public@demo.in"),
    )
    assert resp.status_code == 403


def test_policy_simulation_returns_formulas_and_uncertainty() -> None:
    resp = client.post(
        "/api/v1/simulations/policy",
        json={"village": "Rau", "circle_rate_multiplier": 1.2, "compensation_multiplier": 2.0},
        headers=_login("policy@demo.in"),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "formulas" in body
    assert "uncertainty_band_inr" in body["impact"]
    assert "evidence_trail" in body
