"""Integration tests for Phase C Land Records (Maker-Checker, History & Role Masking)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_public_cannot_create_land_record() -> None:
    res = client.post(
        "/api/v1/land-records",
        headers=_login("public@demo.in"),
        json={
            "village": "Rau",
            "khasra_number": "999/1",
            "area_hectares": 1.25,
            "source": "Unauthorized attempt",
        },
    )
    assert res.status_code == 403


def test_maker_checker_approval_history_and_masking() -> None:
    maker_headers = _login("official@demo.in")
    checker_headers = _login("policy@demo.in")
    pub_headers = _login("public@demo.in")

    created = client.post(
        "/api/v1/land-records",
        headers=maker_headers,
        json={
            "ulpin": "23000000000001",
            "village": "Rau",
            "khasra_number": "C-TEST/1",
            "khata_number": "KH-42",
            "owner_count": 2,
            "land_use": "AGRICULTURAL",
            "area_hectares": 1.5,
            "mutation_status": "PENDING",
            "diversion_status": "AGRICULTURAL",
            "encumbrance_notes": "Bank mortgage (restricted)",
            "revenue_court_status": "PENDING",
            "land_revenue_dues_inr": 450.0,
            "source": "Official Entry Academic Test",
            "is_demo": True,
        },
    )
    assert created.status_code == 201, created.text
    rid = created.json()["record_id"]
    assert created.json()["workflow_status"] == "PENDING_APPROVAL"

    # Maker cannot approve their own entry
    self_approve = client.post(
        f"/api/v1/land-records/{rid}/review",
        headers=maker_headers,
        json={"decision": "APPROVE", "reviewer_note": "Self-approval attempt"},
    )
    assert self_approve.status_code == 400

    # Checker approves -> immutable history snapshot created
    approved = client.post(
        f"/api/v1/land-records/{rid}/review",
        headers=checker_headers,
        json={"decision": "APPROVE", "reviewer_note": "Verified test entry"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["workflow_status"] == "APPROVED"

    # Public sees approved record with masked court/encumbrance fields & NOT CERTIFIED notice
    pub_view = client.get(f"/api/v1/land-records/{rid}", headers=pub_headers)
    assert pub_view.status_code == 200
    body = pub_view.json()
    assert body["record"]["revenue_court_status"] == "hidden for your role"
    assert body["record"]["encumbrance_notes"] == "hidden for your role"
    assert "NOT A CERTIFIED COPY" in body["record"]["certification_notice"]
    assert len(body["history"]) >= 1
