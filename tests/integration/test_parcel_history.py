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


def test_parcel_history_requires_auth() -> None:
    resp = client.get("/api/v1/parcels/23000000000001/history")
    assert resp.status_code == 401


def test_parcel_history_missing_returns_404() -> None:
    resp = client.get(
        "/api/v1/parcels/99999999999999/history", headers=_login()
    )
    assert resp.status_code == 404
