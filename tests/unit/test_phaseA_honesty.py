"""Unit & integration tests for Phase A honesty, NDVI calculation, flood bands & DB counts."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.data_hub import classify_flood_risk
from app.api.reports import PdfReportRequest, _sanitize_results_for_role
from app.main import app

client = TestClient(app)


def test_pdf_request_forbids_extra_client_fields() -> None:
    with pytest.raises(ValidationError):
        PdfReportRequest(
            run_id="00000000-0000-0000-0000-000000000001",
            results={"fake": 123},  # type: ignore[call-arg]
        )


def test_sanitize_results_masks_litigation_for_public() -> None:
    raw = {"total_area": 12.5, "pending_cases": 4, "dhi_total": 1.898}
    masked = _sanitize_results_for_role(raw, "PUBLIC")
    assert masked["total_area"] == 12.5
    assert masked["pending_cases"] == "hidden for your role"
    assert masked["dhi_total"] == "hidden for your role"

    visible = _sanitize_results_for_role(raw, "POLICYMAKER")
    assert visible == raw


def test_classify_flood_risk_bands() -> None:
    assert classify_flood_risk(510.0, 520.0, 540.0) == "HIGH"
    assert classify_flood_risk(530.0, 520.0, 540.0) == "MODERATE"
    assert classify_flood_risk(560.0, 520.0, 540.0) == "LOW"


def test_stats_overview_returns_live_db_counts() -> None:
    resp = client.get("/api/v1/stats/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["district"] == "Indore"
    assert "not an official" in body["notice"].lower()
    assert body["counts"]["total_parcels"] > 0
    assert body["counts"]["villages"] > 0


def test_ndvi_compute_helper_when_numpy_present() -> None:
    numpy = pytest.importorskip("numpy")
    from app.api.data_hub import compute_ndvi_stats

    red = numpy.array([[100, 200], [0, 50]], dtype="float64")
    nir = numpy.array([[300, 200], [100, 150]], dtype="float64")
    stats = compute_ndvi_stats(red, nir)
    assert stats is not None
    assert stats["pixel_count"] == 3
    assert -1.0 <= stats["ndvi_min"] <= stats["ndvi_mean"] <= stats["ndvi_max"] <= 1.0
