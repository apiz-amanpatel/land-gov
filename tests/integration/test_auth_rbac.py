from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str = "Demo@12345") -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_unauthenticated_returns_401() -> None:
    res = client.get("/api/v1/admin/users")
    assert res.status_code == 401


def test_public_cannot_access_admin_or_simulations() -> None:
    pub = _login("public@demo.in")
    headers = {"Authorization": f"Bearer {pub}"}

    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
    sim_res = client.post(
        "/api/v1/simulations/dhi",
        headers=headers,
        json={"parcel_ulpins": ["23000000000001"]},
    )
    assert sim_res.status_code == 403


def test_admin_can_list_users_but_cannot_simulate() -> None:
    adm = _login("admin@demo.in")
    headers = {"Authorization": f"Bearer {adm}"}

    assert client.get("/api/v1/admin/users", headers=headers).status_code == 200
    sim_res = client.post(
        "/api/v1/simulations/dhi",
        headers=headers,
        json={"parcel_ulpins": ["23000000000001"]},
    )
    assert sim_res.status_code == 403
