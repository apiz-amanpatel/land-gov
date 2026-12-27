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


def test_layers_requires_auth() -> None:
    resp = client.get("/api/v1/layers")
    assert resp.status_code == 401


def test_layers_invalid_type_returns_422() -> None:
    resp = client.get("/api/v1/layers?layer_type=INVALID", headers=_login())
    assert resp.status_code == 422


def test_layers_returns_geojson() -> None:
    resp = client.get(
        "/api/v1/layers?layer_type=VILLAGE_BOUNDARY", headers=_login()
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "FeatureCollection"
    assert isinstance(body["features"], list)
