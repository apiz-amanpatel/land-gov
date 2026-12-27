"""Phase E: Multi-Model ML API (Survival, Competing Outcomes, Anomaly Detector, Climate Normals & Registry)."""

import json
import math
from datetime import date
from functools import lru_cache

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


@lru_cache(maxsize=2)
def _load_survival_top_maps() -> dict[str, list[str]]:
    p = MODEL_DIR / "survival_latest.joblib"
    if not p.exists():
        return {}
    try:
        art = joblib.load(p)
        return dict(art.get("top_maps") or {})
    except Exception:
        return {}


def _resolve_canonical_sector(raw_sector: str, known_sectors: list[str]) -> str:
    """Map free-text sector inputs (e.g., 'building a mall') to canonical PARIVESH training sectors."""
    s = (raw_sector or "").strip()
    if not s or not known_sectors:
        return s or "Missing"
    low = s.lower()

    for k in known_sectors:
        if k.lower() == low:
            return k
    for k in known_sectors:
        if low in k.lower() or k.lower() in low:
            return k

    keyword_rules: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (
            ("mall", "building", "construction", "housing", "township", "apartment", "flat", "residential", "commercial", "hotel", "hospital", "complex", "school", "college", "real estate", "plaza", "office", "it park", "shop"),
            ("building", "construction", "township", "area development"),
        ),
        (
            ("mine", "mining", "quarry", "stone", "sand", "gravel", "boulder", "murrum", "mineral", "coal", "limestone", "brick"),
            ("minor minerals", "mining of minerals", "mining"),
        ),
        (
            ("road", "highway", "expressway", "bridge", "flyover", "rail", "metro", "airport", "pipeline", "cable", "ofc", "transmission", "corridor", "infra"),
            ("infrastructure", "highway", "re-diversion", "pipeline", "linear"),
        ),
        (
            ("factory", "industry", "industrial", "plant", "pharma", "chemical", "steel", "cement", "textile", "sugar", "distillery", "manufacturing", "warehouse", "logistics"),
            ("industrial", "manufacturing", "metallurgical", "chemical", "environment clearance"),
        ),
        (
            ("forest", "tree", "wildlife", "sanctuary", "diversion"),
            ("forest clearance", "forest", "re-diversion"),
        ),
        (
            ("solar", "wind", "thermal", "hydro", "power", "energy", "electricity"),
            ("thermal", "hydro", "power", "energy", "river valley"),
        ),
        (
            ("water", "dam", "canal", "irrigation", "river", "stp", "sewage", "waste"),
            ("river valley", "irrigation", "water", "waste"),
        ),
    ]

    for user_kws, target_kws in keyword_rules:
        if any(uk in low for uk in user_kws):
            for tk in target_kws:
                for k in known_sectors:
                    if tk in k.lower():
                        return k
    return s


def _resolve_canonical_org_type(raw_org: str, known_orgs: list[str]) -> str:
    s = (raw_org or "").strip()
    if not s or not known_orgs:
        return s or "Missing"
    low = s.lower()
    for k in known_orgs:
        if k.lower() == low:
            return k
    for k in known_orgs:
        if low in k.lower() or k.lower() in low:
            return k
    org_rules = [
        (("private", "pvt", "ltd", "llp", "company"), ("private",)),
        (("govt", "government", "state", "central", "municipal", "authority", "psu"), ("state government", "central government", "government", "psu")),
        (("individual", "proprietor", "farmer", "person", "self"), ("individual", "proprietor")),
        (("partnership", "firm"), ("partnership",)),
        (("trust", "society", "ngo"), ("trust", "society")),
    ]
    for user_kws, target_kws in org_rules:
        if any(uk in low for uk in user_kws):
            for tk in target_kws:
                for k in known_orgs:
                    if tk in k.lower():
                        return k
    return s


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


@lru_cache(maxsize=2)
def _load_survival_ref_meta() -> list[dict]:
    p = MODEL_DIR / "survival_latest.joblib"
    if not p.exists():
        return []
    try:
        art = joblib.load(p)
        return list(art.get("ref_meta") or [])
    except Exception:
        return []


def _select_sector_matched_similar(
    resolved_sector: str,
    raw_sector: str,
    state_val: str,
    land_ha: float,
    cost_lakhs: float,
    fallback: list[dict],
) -> list[dict]:
    """Ensure Similar Past Proposals prioritize matching sector & state rather than unrelated high-variance rows."""
    ref_meta = _load_survival_ref_meta()
    if not ref_meta:
        return fallback

    rs_low = (resolved_sector or "").strip().lower()
    raw_low = (raw_sector or "").strip().lower()
    st_up = (state_val or "MADHYA PRADESH").strip().upper()
    log_l = math.log1p(max(0.0, float(land_ha or 0.0)))
    log_c = math.log1p(max(0.0, float(cost_lakhs or 0.0)))

    # Key tokens from resolved sector (excluding generic filler words)
    stop = {"for", "and", "the", "of", "in", "to", "form", "application", "project", "projects", "other", "missing"}
    sec_tokens = [w for w in rs_low.replace("/", " ").replace("-", " ").split() if len(w) >= 3 and w not in stop]

    scored: list[tuple[int, int, float, dict]] = []
    for item in ref_meta:
        item_sec = str(item.get("sector") or "").strip().lower()
        exact_sec = item_sec == rs_low or (raw_low and raw_low in item_sec)
        token_sec = bool(sec_tokens) and any(t in item_sec for t in sec_tokens)
        if not exact_sec and not token_sec:
            continue
        sec_tier = 0 if exact_sec else 1
        state_tier = 0 if str(item.get("state") or "").upper() == st_up else 1
        il = math.log1p(max(0.0, float(item.get("land_area_ha") or 0.0)))
        ic = math.log1p(max(0.0, float(item.get("cost_lakhs") or 0.0)))
        num_dist = round(math.hypot(il - log_l, ic - log_c), 3)
        scored.append((sec_tier, state_tier, num_dist, {**item, "distance": num_dist}))

    if not scored:
        return fallback

    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    chosen = [x[3] for x in scored[:5]]
    if len(chosen) < 5:
        seen = {c.get("proposal_id") for c in chosen}
        for fb in fallback:
            if fb.get("proposal_id") not in seen:
                chosen.append(fb)
                seen.add(fb.get("proposal_id"))
            if len(chosen) >= 5:
                break
    return chosen


@router.post("/survival/predict")
async def run_survival_prediction(
    payload: SurvivalPredictRequest,
    _user: User = Depends(get_current_user),
):
    data = payload.model_dump(mode="json")
    raw_sector = data.get("sector", "")
    top_maps = _load_survival_top_maps()
    resolved_sector = _resolve_canonical_sector(raw_sector, top_maps.get("sector", []))
    resolved_org = _resolve_canonical_org_type(data.get("org_type", ""), top_maps.get("org_type", []))
    data["sector"] = resolved_sector
    data["org_type"] = resolved_org
    try:
        result = predict_survival(data)
        result["resolved_sector"] = resolved_sector
        result["resolved_org_type"] = resolved_org
        result["similar_past_projects"] = _select_sector_matched_similar(
            resolved_sector=resolved_sector,
            raw_sector=raw_sector,
            state_val=data.get("state", "MADHYA PRADESH"),
            land_ha=float(data.get("land_area_ha") or 0.0),
            cost_lakhs=float(data.get("cost_lakhs") or 0.0),
            fallback=list(result.get("similar_past_projects") or []),
        )
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/survival/retrain")
async def retrain_survival_model(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        card = train_survival_model()
        _load_survival_top_maps.cache_clear()
        _load_survival_ref_meta.cache_clear()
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
