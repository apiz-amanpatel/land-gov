"""Unit tests verifying the repo-committed All-India PARIVESH survival model artifact."""

import json
from pathlib import Path

import joblib

from app.services.survival_model import (
    APPLICATION_TIME_FEATURES,
    DEFAULT_MODEL_DIR,
    EXCLUDED_LEAKAGE_OR_PII,
    predict_survival,
)


def test_committed_model_files_exist() -> None:
    assert (DEFAULT_MODEL_DIR / "survival_latest.joblib").exists()
    assert (DEFAULT_MODEL_DIR / "survival_latest_card.json").exists()
    assert (DEFAULT_MODEL_DIR / "audit_summary.json").exists()


def test_committed_model_card_metrics_and_no_leakage() -> None:
    card = json.loads((DEFAULT_MODEL_DIR / "survival_latest_card.json").read_text(encoding="utf-8"))
    assert card["n_total"] > 50_000
    assert card["metrics"]["beats_baseline"] is True
    assert card["metrics"]["beats_state_km_baseline"] is True
    assert card["metrics"]["cox_c_index"] > card["metrics"]["state_km_c_index"]
    assert "model_comparison" in card["metrics"]
    assert "ph_assumption_test" in card
    assert len(card["ph_assumption_test"]) >= 5
    assert "app_year" in EXCLUDED_LEAKAGE_OR_PII
    assert not (set(APPLICATION_TIME_FEATURES) & set(EXCLUDED_LEAKAGE_OR_PII))
    assert "organization_name" not in APPLICATION_TIME_FEATURES


def test_committed_model_artifact_has_no_pii() -> None:
    art = joblib.load(DEFAULT_MODEL_DIR / "survival_latest.joblib")
    forbidden_keys = {"organization_name", "organization_street", "applicant_city", "project_name", "proposal_url"}
    for row in art["ref_meta"]:
        assert not (forbidden_keys & set(row.keys()))


def test_predict_with_committed_artifact_returns_valid_bounds() -> None:
    res = predict_survival(
        {
            "state": "MADHYA PRADESH",
            "sector": "Mining of minerals",
            "eia_category": "B2",
            "clearance_track": "SIA",
            "clearance_category": "EC",
            "proposal_type": "New",
            "land_area_ha": 2.5,
            "forest_area_ha": 0.0,
            "cost_lakhs": 100.0,
            "org_type": "Private Limited",
        }
    )
    assert 0.0 <= res["prob_approved_180d"] <= 1.0
    assert 0.0 <= res["prob_approved_365d"] <= 1.0
    assert res["prob_approved_365d"] >= res["prob_approved_180d"]
    assert 0.0 <= res["state_km_180d"] <= 1.0
    assert len(res["similar_past_projects"]) == 5
    assert len(res["shap_contributions"]) > 0
