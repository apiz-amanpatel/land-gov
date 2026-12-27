"""Integration tests for Phase 6 Innovation Portal."""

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


def test_innovation_programs_and_pilots_geojson() -> None:
    headers = _login("public@demo.in")
    resp = client.get("/api/v1/innovation/programs", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["district"] == "Indore"

    geo = client.get("/api/v1/innovation/pilots/geojson", headers=headers)
    assert geo.status_code == 200
    assert geo.json()["type"] == "FeatureCollection"
