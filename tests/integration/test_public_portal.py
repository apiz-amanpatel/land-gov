"""Integration tests for Phase B unauthenticated Public Portal (Indore District)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_public_parcels_and_know_your_land_no_login_zero_pii() -> None:
    res = client.get("/api/v1/public/parcels?village=Rau&limit=5")
    assert res.status_code == 200
    body = res.json()
    assert body["type"] == "FeatureCollection"
    for feat in body["features"]:
        props = feat["properties"]
        assert "owner_name" not in props
        assert props["cases_masked"] is True
        assert props["mask_reason"] == "hidden for your role"

    kyl = client.get("/api/v1/public/know-your-land?ulpin=23000000000001")
    assert kyl.status_code == 200
    data = kyl.json()
    assert data["disputes"]["mask_reason"] == "hidden for your role"
    assert "en" in data["plain_language"] and "hi" in data["plain_language"]
    assert "owner_name" not in data["parcel"]


def test_public_calculator_honest_when_no_rate_uploaded() -> None:
    res = client.post(
        "/api/v1/public/calculator",
        json={"village": "NoSuchVillageXYZ", "land_use": "AGRICULTURAL", "area_sqm": 500},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is False
    assert "never invented" in body["message"].lower()


def test_guideline_rate_upload_requires_official_role() -> None:
    anon = client.post(
        "/api/v1/public/rates",
        json={
            "village": "Rau",
            "land_use": "AGRICULTURAL",
            "rate_per_sqm_inr": 1000,
            "stamp_duty_pct": 7.5,
            "registration_fee_pct": 3.0,
            "effective_date": "2026-04-01",
            "source": "IGRMP Test",
        },
    )
    assert anon.status_code == 401


def test_grievance_honeypot_and_tracking_flow() -> None:
    spam = client.post(
        "/api/v1/public/grievances",
        json={
            "request_type": "GRIEVANCE",
            "village": "Rau",
            "message": "Spam bot message text here",
            "website": "http://spam.example",
        },
    )
    assert spam.status_code == 400

    ok = client.post(
        "/api/v1/public/grievances",
        json={
            "request_type": "CORRECTION",
            "village": "Rau",
            "khasra_number": "101/1",
            "message": "Area value mismatch check requested for academic test.",
            "contact": "citizen@example.com",
            "website": "",
        },
    )
    assert ok.status_code == 201, ok.text
    tn = ok.json()["tracking_number"]
    assert tn.startswith("IND-")

    tracked = client.get(f"/api/v1/public/grievances/{tn}")
    assert tracked.status_code == 200
    assert "contact" not in tracked.json()
    assert "contact_hash" not in tracked.json()


def test_public_library_datasets_projects_accessible_without_login() -> None:
    assert client.get("/api/v1/public/library").status_code == 200
    assert client.get("/api/v1/public/datasets").status_code == 200
    assert client.get("/api/v1/public/projects").status_code == 200
