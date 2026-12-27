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


def test_spatial_intersect_requires_auth() -> None:
    resp = client.post(
        "/api/v1/spatial/intersect",
        json={
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[75.85, 22.71], [75.86, 22.71], [75.86, 22.72], [75.85, 22.71]]],
            }
        },
    )
    assert resp.status_code == 401


def test_spatial_intersect_invalid_geom_422() -> None:
    resp = client.post(
        "/api/v1/spatial/intersect",
        headers=_login(),
        json={"geometry": {"type": "Point", "coordinates": [75.85, 22.71]}},
    )
    assert resp.status_code == 422


def test_proximity_missing_parcel_404() -> None:
    resp = client.get(
        "/api/v1/parcels/99999999999999/proximity", headers=_login()
    )
    assert resp.status_code == 404
