"""Unit tests verifying the repo-committed LEAK-FREE PARIVESH survival model artifact."""

import json

import joblib

from app.services.survival_model import (
    DEFAULT_MODEL_DIR,
    predict_survival,
)


def test_committed_model_files_exist() -> None:
    assert (DEFAULT_MODEL_DIR / "survival_latest.joblib").exists()
    assert (DEFAULT_MODEL_DIR / "survival_latest_card.json").exists()
    assert (DEFAULT_MODEL_DIR / "audit_summary.json").exists()


def test_committed_model_card_is_leak_free() -> None:
    card = json.loads((DEFAULT_MODEL_DIR / "survival_latest_card.json").read_text(encoding="utf-8"))
    assert card.get("leak_free") is True
    assert card["n_total"] > 50_000
    assert card["metrics"]["beats_baseline"] is True
    assert card["metrics"]["cox_c_index"] > card["metrics"]["state_km_c_index"]
    excluded = set(card["excluded_leakage_or_pii"])
    for leaky in ("Category", "Project Category", "Project Category (Code)", "Organization Legal Status", "form_type"):
        assert leaky in excluded


def test_committed_model_artifact_has_no_pii() -> None:
    art = joblib.load(DEFAULT_MODEL_DIR / "survival_latest.joblib")
    forbidden_keys = {"organization_name", "organization_street", "applicant_city", "project_name", "proposal_url"}
    for row in art["ref_meta"]:
        assert not (forbidden_keys & set(row.keys()))


def test_predict_with_committed_artifact_returns_valid_bounds() -> None:
    res = predict_survival(
        {
            "state": "MADHYA PRADESH",
            "sector": "MIN",
            "clearance_track": "SIA",
            "proposal_type": "New",
            "land_area_ha": 2.5,
            "forest_area_ha": 0.0,
            "cost_lakhs": 100.0,
        }
    )
    assert res.get("leak_free") is True
    assert 0.0 <= res["prob_approved_180d"] <= 1.0
    assert 0.0 <= res["prob_approved_365d"] <= 1.0
    assert res["prob_approved_365d"] >= res["prob_approved_180d"]
    assert len(res["similar_past_projects"]) == 5
