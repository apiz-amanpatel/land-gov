from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
BODY = {"description": "Ordinary sand mining on river bed", "land_ha": 3, "cost_lakhs": 40}


def test_requires_login():
    assert client.post("/api/v1/models/audited/assess", json=BODY).status_code == 401


def test_assess_and_card():
    token = client.post("/api/v1/auth/login",
                        json={"email": "policy@demo.in", "password": "Demo@12345"}).json()["access_token"]
    r = client.post("/api/v1/models/audited/assess", json=BODY, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sector"] == "MIN" and 0 <= body["rejection_risk"] <= 1
    assert body["approval_within_days"]["365"]["past_cases"] >= 30
    assert client.get("/api/v1/models/audited/card").json()["grant_within_365"]["beats_baseline"] is False
