"""Integration tests for Phase 1 cadastral search & GeoJSON importer."""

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


def test_parcel_search_requires_auth() -> None:
    resp = client.get("/api/v1/parcels/search?village=Rau")
    assert resp.status_code == 401


def test_public_user_cannot_import_cadastral() -> None:
    files = {"file": ("test.geojson", b'{"type":"FeatureCollection","features":[]}', "application/json")}
    resp = client.post("/api/v1/parcels/import/preview", files=files, headers=_login("public@demo.in"))
    assert resp.status_code == 403


def test_parcel_search_masks_disputes_for_public() -> None:
    resp = client.get("/api/v1/parcels/search?village=Rau", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    data = resp.json()
    assert data["type"] == "FeatureCollection"
    for feat in data["features"]:
        assert feat["properties"]["cases_masked"] is True
        assert feat["properties"]["mask_reason"] == "hidden for your role"
