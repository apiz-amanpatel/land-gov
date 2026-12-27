"""Phase E: Multi-Model ML API (Survival, Competing Outcomes, Anomaly Detector, Climate Normals & Registry)."""

import json
import math
from datetime import date

import joblib
import numpy as np
import pandas as pd
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models.user import User
from app.services.survival_model import (
    COST_MAX_LAKHS,
    LAND_MAX_HA,
    MODEL_DIR,
    load_model_card,
    predict_survival,
    train_survival_model,
)

router = APIRouter(prefix="/models", tags=["ml-models"])


class SurvivalPredictRequest(BaseModel):
    sector: str = Field(default="Mining of minerals", max_length=200)
    category: str = Field(default="B2", max_length=40)
    clearance_track: str | None = Field(default=None, max_length=16)
    clearance_category: str | None = Field(default=None, max_length=40)
    eia_category: str | None = Field(default=None, max_length=40)
    proposal_type: str | None = Field(default="New", max_length=40)
    state: str = Field(default="MADHYA PRADESH", max_length=80)
    land_area_ha: float = Field(default=1.5, ge=0.0, le=500000.0)
    forest_area_ha: float = Field(default=0.0, ge=0.0, le=500000.0)
    cost_lakhs: float = Field(default=50.0, ge=0.0, le=10_000_000.0)
    sub_district: str = Field(default="Indore", max_length=120)
    district: str = Field(default="Indore", max_length=120)
    org_type: str = Field(default="Private Limited", max_length=160)
    application_date: date | None = None


@router.get("/registry")
async def get_model_registry():
    """Return status cards for every trained ML model & companion rule-based index."""
    card_files = [
        ("audited_proposal_check", "ml_models/model_cards.json"),
        ("survival_coxph_leakfree", "survival_latest_card.json"),
        ("outcome_screening_leakfree", "outcome_screening_card.json"),
        ("anomaly_detector", "anomaly_detector_card.json"),
        ("indore_climate", "indore_climate_card.json"),
    ]
    models = []
    app_dir = Path(__file__).resolve().parents[1]
    for key, fname in card_files:
        p = (app_dir / fname) if fname.startswith("ml_models/") else (MODEL_DIR / fname)
        if p.exists():
            models.append({"model_key": key, "available": True, "card": json.loads(p.read_text(encoding="utf-8"))})
        else:
            models.append({"model_key": key, "available": False, "card": None})
    return {
        "models": models,
        "rule_based_models": [
            {"name": "Dispute Hazard Index (DHI, Eq. 3.2)", "type": "Rule-based score — NOT trained ML"},
            {"name": "Agricultural Diversion Probability (Eq. 3.1)", "type": "Rule-based score — NOT trained ML"},
        ],
    }


@router.get("/survival/card")
async def get_survival_model_card():
    card = load_model_card()
    if card is None:
        return {
            "trained": False,
            "message": "Survival model has not been trained yet. An admin can click Retrain.",
            "rule_based_models": [
                {"name": "Dispute Hazard Index (DHI, Eq. 3.2)", "type": "Rule-based score — NOT trained ML"},
                {"name": "Agricultural Diversion Probability (Eq. 3.1)", "type": "Rule-based score — NOT trained ML"},
            ],
        }
    return {"trained": True, **card}


@router.post("/survival/predict")
async def run_survival_prediction(
    payload: SurvivalPredictRequest,
    _user: User = Depends(get_current_user),
):
    try:
        return predict_survival(payload.model_dump(mode="json"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/survival/retrain")
async def retrain_survival_model(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        card = train_survival_model()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model training failed: {type(exc).__name__}: {exc}",
        )
    await log_audit(
        db,
        action="ML_SURVIVAL_RETRAIN",
        user_id=admin.user_id,
        entity="survival_model",
        entity_id=card["version"],
        details={
            "cox_c_index": card["metrics"]["cox_c_index"],
            "beats_baseline": card["metrics"]["beats_baseline"],
        },
    )
    await db.commit()
    return {"retrained": True, **card}


class OutcomePredictRequest(BaseModel):
    state: str = Field(default="MADHYA PRADESH", max_length=80)
    clearance_track: str = Field(default="SIA", max_length=16)
    clearance_category: str = Field(default="EC", max_length=40)
    eia_category: str = Field(default="B2", max_length=40)
    proposal_type: str = Field(default="New", max_length=40)
    form_type: str = Field(default="EC_General", max_length=64)
    org_type: str = Field(default="Private Limited", max_length=160)
    alt_site_examined: str = Field(default="NA_SiteSpecific", max_length=64)
    land_area_ha: float = Field(default=2.0, ge=0.0, le=500000.0)
    forest_area_ha: float = Field(default=0.0, ge=0.0, le=500000.0)
    cost_lakhs: float = Field(default=100.0, ge=0.0, le=10_000_000.0)
    emp_const: float = Field(default=25.0, ge=0.0)
    emp_oper: float = Field(default=25.0, ge=0.0)
    paf: float = Field(default=0.0, ge=0.0)
    villages_affected: float = Field(default=0.0, ge=0.0)
    violation_involved: bool = False
    litigation_pending: bool = False
    gov_restriction: bool = False


@router.post("/outcome/predict")
async def run_outcome_screening(
    payload: OutcomePredictRequest,
    _user: User = Depends(get_current_user),
):
    path = MODEL_DIR / "outcome_screening.joblib"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Outcome screening model not found.")
    art = joblib.load(path)
    row = pd.DataFrame(
        [
            {
                "state": payload.state.strip().upper(),
                "clearance_track": payload.clearance_track.strip().upper(),
                "clearance_category": payload.clearance_category.strip().upper(),
                "eia_category": payload.eia_category.strip().upper(),
                "proposal_type": payload.proposal_type.strip(),
                "form_type": payload.form_type.strip(),
                "org_type": payload.org_type.strip(),
                "alt_site_examined": payload.alt_site_examined.strip(),
                "log_land": math.log1p(payload.land_area_ha),
                "log_cost": math.log1p(payload.cost_lakhs),
                "log_forest": math.log1p(payload.forest_area_ha),
                "has_forest": 1.0 if payload.forest_area_ha > 0 else 0.0,
                "land_missing": 0.0,
                "cost_missing": 0.0,
                "violation_involved": 1.0 if payload.violation_involved else 0.0,
                "litigation_pending": 1.0 if payload.litigation_pending else 0.0,
                "gov_restriction": 1.0 if payload.gov_restriction else 0.0,
                "log_emp_const": math.log1p(payload.emp_const),
                "log_emp_oper": math.log1p(payload.emp_oper),
                "has_paf": 1.0 if payload.paf > 0 else 0.0,
                "log_villages": math.log1p(payload.villages_affected),
            }
        ]
    )
    X = art["pre"].transform(row[art["cat_cols"] + art["num_cols"]])
    probs = art["clf"].predict_proba(X)[0]
    return {
        "model_version": art["version"],
        "probabilities": {c: round(float(p), 4) for c, p in zip(art["classes"], probs)},
        "advisory_only": True,
        "note": "Competing-risks screening among finalized proposals (granted/withdrawn/rejected). Never automates rejection.",
    }


class AnomalyScoreRequest(BaseModel):
    land_area_ha: float = Field(ge=0.0)
    cost_lakhs: float = Field(ge=0.0)
    forest_area_ha: float = Field(default=0.0, ge=0.0)
    emp_const: float = Field(default=0.0, ge=0.0)
    emp_oper: float = Field(default=0.0, ge=0.0)


@router.post("/anomaly/score")
async def score_submission_anomaly(
    payload: AnomalyScoreRequest,
    _user: User = Depends(get_current_user),
):
    """Combined deterministic unit-error rules + IsolationForest anomaly detector."""
    path = MODEL_DIR / "anomaly_detector.joblib"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Anomaly detector model not found.")
    art = joblib.load(path)
    rule_flags = []
    if payload.cost_lakhs > COST_MAX_LAKHS:
        rule_flags.append("cost_above_1e7_lakhs_unit_error")
    if payload.land_area_ha > LAND_MAX_HA:
        rule_flags.append("land_above_5e5_ha_outlier")

    log_land = math.log1p(min(payload.land_area_ha, 1e12))
    log_cost = math.log1p(min(payload.cost_lakhs, 1e15))
    vec = pd.DataFrame(
        [
            {
                "log_land": log_land,
                "log_cost": log_cost,
                "log_forest": math.log1p(min(payload.forest_area_ha, 1e9)),
                "log_emp_const": math.log1p(min(payload.emp_const, 1e8)),
                "log_emp_oper": math.log1p(min(payload.emp_oper, 1e8)),
                "log_cost_per_ha": log_cost - log_land,
            }
        ],
        columns=art["feature_cols"],
    )
    Xs = art["scaler"].transform(vec)
    iso_pred = int(art["iso"].predict(Xs)[0])
    iso_score = round(float(art["iso"].decision_function(Xs)[0]), 4)
    return {
        "model_version": art["version"],
        "is_anomaly": bool(rule_flags or iso_pred == -1),
        "rule_flags": rule_flags,
        "isolation_forest_flag": iso_pred == -1,
        "isolation_forest_score": iso_score,
    }


@router.get("/climate/normals")
async def get_indore_climate_normals():
    """Public 35-year real Open-Meteo ERA5 monthly climate normals for Indore (1991-2025)."""
    p = MODEL_DIR / "indore_climate_card.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Climate model card not found.")
    return json.loads(p.read_text(encoding="utf-8"))
