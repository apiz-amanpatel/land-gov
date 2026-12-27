"""Integration & unit tests for Phase D PARIVESH MP Project Tracker."""

from fastapi.testclient import TestClient

from app.main import app
from app.scripts.import_parivesh import normalize_status

client = TestClient(app)


def test_parivesh_status_normalization() -> None:
    assert normalize_status("EC Granted") == "APPROVED"
    assert normalize_status("Stage-II Accorded") == "APPROVED"
    assert normalize_status("EC Rejected") == "REJECTED"
    assert normalize_status("Standard ToR Granted") == "TOR_ONLY"
    assert normalize_status("Pending at MS SEIAA") == "PENDING"
    assert normalize_status("DELISTED_BY_SYSTEM") == "DELISTED_UNKNOWN"
    assert normalize_status("") == "DELISTED_UNKNOWN"


def test_projects_indore_list_analytics_and_attribution() -> None:
    res = client.get("/api/v1/projects?district=Indore&limit=10")
    assert res.status_code == 200
    body = res.json()
    assert body["licence"] == "ODbL 1.0"
    assert "PARIVESH" in body["attribution"]
    assert "does NOT mean construction" in body["notice"]
    assert body["total"] > 0
    for p in body["projects"]:
        assert p["construction_status"] == "NOT_REPORTED" or p["construction_status"] in ("NOT_STARTED", "ONGOING", "COMPLETED", "HALTED")
        assert "organization_name" not in p
        assert "organization_street" not in p

    an = client.get("/api/v1/projects/analytics?district=Indore")
    assert an.status_code == 200
    assert an.json()["snapshot_date"] is not None
    assert len(an.json()["by_status"]) > 0

    geo = client.get("/api/v1/projects/geojson?district=Indore")
    assert geo.status_code == 200
    assert geo.json()["type"] == "FeatureCollection"
    assert len(geo.json()["features"]) > 0


def test_construction_progress_requires_official_role() -> None:
    anon = client.post(
        "/api/v1/projects/1/progress",
        json={"progress_status": "ONGOING", "source_name": "Test", "source_date": "2026-12-01"},
    )
    assert anon.status_code == 401
