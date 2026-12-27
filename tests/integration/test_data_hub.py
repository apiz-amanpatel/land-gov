"""Integration tests for Phase 2 Data Hub & Village Data Quality."""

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


def test_data_hub_sources_requires_auth() -> None:
    resp = client.get("/api/v1/data-hub/sources")
    assert resp.status_code == 401


def test_data_hub_lists_indore_adapters() -> None:
    resp = client.get("/api/v1/data-hub/sources", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    keys = {s["source_key"] for s in resp.json()["sources"]}
    assert {"osm_indore", "bhuvan_wms", "open_meteo", "openalex", "mp_bhulekh", "ecourts"}.issubset(keys)


def test_village_data_quality_returns_scores() -> None:
    resp = client.get("/api/v1/villages/data-quality", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    assert resp.json()["district"] == "Indore"


def test_village_summary_matches_partial_name_and_masks_disputes() -> None:
    resp = client.get("/api/v1/villages/Rau/summary", headers=_login("public@demo.in"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["parcel_count"] > 0
    assert body["cases_masked"] is True
    assert body["mask_reason"] == "hidden for your role"
    assert body["pending_cases"] is None
