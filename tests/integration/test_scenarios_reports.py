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


def test_scenarios_requires_auth() -> None:
    resp = client.get("/api/v1/scenarios")
    assert resp.status_code == 401


def test_scenarios_public_cannot_create() -> None:
    resp = client.post(
        "/api/v1/scenarios",
        headers=_login(),
        json={"name": "Unauthorized", "model": "DHI", "parameters": {}},
    )
    assert resp.status_code == 403


def test_pdf_report_returns_application_pdf() -> None:
    resp = client.post(
        "/api/v1/reports/pdf",
        headers=_login(),
        json={
            "title": "Test Report",
            "model": "DHI",
            "assumptions": {"w1": 0.5},
            "results": {"dhi_total": 1.898, "parcels": 3},
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")
