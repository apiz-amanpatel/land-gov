"""Integration tests for Phase 5 Analytics & Explainability."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "public@demo.in", password: str = "Demo@12345") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_analytics_hotspots_litigation_masked_for_public() -> None:
    resp = client.get("/api/v1/analytics/hotspots?metric=litigation", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["masked"] is True
    assert body["mask_reason"] == "hidden for your role"


def test_analytics_explain_parcel_masks_dhi_for_public() -> None:
    resp = client.get("/api/v1/analytics/explain/23000000000001", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["dhi_explanation"]["masked"] is True
    assert body["dhi_explanation"]["mask_reason"] == "hidden for your role"
