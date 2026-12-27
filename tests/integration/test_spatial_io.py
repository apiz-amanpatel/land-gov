from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "public@demo.in") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_validate_geojson_requires_auth() -> None:
    resp = client.post(
        "/api/v1/spatial/validate-geojson",
        json={"geojson": {"type": "FeatureCollection", "features": []}},
    )
    assert resp.status_code == 401


def test_validate_geojson_reports_bad_feature() -> None:
    resp = client.post(
        "/api/v1/spatial/validate-geojson",
        headers=_login(),
        json={
            "geojson": {
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "geometry": None, "properties": {}}],
            }
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error_count"] == 1
    assert body["valid_count"] == 0


def test_export_masks_disputes_for_public() -> None:
    resp = client.post(
        "/api/v1/spatial/export",
        headers=_login(),
        json={"ulpins": ["23000000000001"], "format": "geojson"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "FeatureCollection"
    if body["features"]:
        assert "dispute_flag" not in body["features"][0]["properties"]
