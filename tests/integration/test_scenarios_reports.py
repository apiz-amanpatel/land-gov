"""Integration tests for saved scenarios and DB-backed PDF reports (Phase A hardened)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "policy@demo.in") -> dict[str, str]:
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
        headers=_login("public@demo.in"),
        json={"name": "Unauthorized", "model": "DHI", "parameters": {}},
    )
    assert resp.status_code == 403


def test_pdf_report_rejects_client_supplied_numbers() -> None:
    resp = client.post(
        "/api/v1/reports/pdf",
        headers=_login("public@demo.in"),
        json={
            "title": "Tampered Report",
            "model": "DHI",
            "assumptions": {"w1": 0.5},
            "results": {"dhi_total": 999.999},
        },
    )
    assert resp.status_code == 422


def test_pdf_report_missing_run_returns_404() -> None:
    resp = client.post(
        "/api/v1/reports/pdf",
        headers=_login("policy@demo.in"),
        json={"run_id": "00000000-0000-0000-0000-000000000099"},
    )
    assert resp.status_code == 404


def test_pdf_report_returns_application_pdf_from_saved_run() -> None:
    headers = _login("policy@demo.in")
    runs_res = client.get("/api/v1/simulations", headers=headers)
    if runs_res.status_code == 200 and runs_res.json():
        run_id = runs_res.json()[0]["run_id"]
    else:
        sim = client.post(
            "/api/v1/simulations/dhi",
            headers=headers,
            json={"parcel_ulpins": ["23000000000001"]},
        )
        assert sim.status_code in (200, 202), sim.text
        run_id = sim.json()["run_id"]

    resp = client.post(
        "/api/v1/reports/pdf",
        headers=headers,
        json={"run_id": run_id, "title": "Saved DB Run Report"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")

    get_resp = client.get(f"/api/v1/reports/runs/{run_id}.pdf", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.content.startswith(b"%PDF")
