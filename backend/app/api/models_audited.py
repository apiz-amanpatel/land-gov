"""Leak-free PARIVESH models trained by ml/train_models.py."""
import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.deps import get_current_user

DIR = Path(__file__).resolve().parents[1] / "ml_models"
NOTE = ("Advisory only, from public PARIVESH environmental and forest clearance records (ODbL 1.0). "
        "Not a land acquisition decision. A human must review.")
router = APIRouter(prefix="/models/audited", tags=["ml-models"])


class Proposal(BaseModel):
    description: str = Field(min_length=3, max_length=300)
    authority: str = Field(default="SIA", pattern="^(SIA|IA|FP)$")
    sector: str = Field(default="", max_length=20)
    state_code: str = Field(default="23", max_length=2)
    proposal_type: str = Field(default="New", pattern="^(New|Expansion|Amendment)$")
    shape: str = Field(default="Non - Linear", max_length=20)
    violation: bool = False
    litigation: bool = False
    land_ha: float = Field(default=1.0, ge=0, le=500000)
    cost_lakhs: float = Field(default=50.0, ge=0, le=10_000_000)
    forest_ha: float = Field(default=0.0, ge=0, le=500000)
    month: int = Field(default=1, ge=1, le=12)


@lru_cache
def _load(name: str):
    if name.endswith(".json"):
        return json.loads((DIR / name).read_text())
    return joblib.load(DIR / name)  # only files shipped with the repository


@router.get("/card")
def card() -> dict:
    return _load("model_cards.json")


@router.post("/assess")
def assess(p: Proposal, _user=Depends(get_current_user)) -> dict:
    suggested = str(_load("sector_tagger.joblib").predict([p.description])[0])
    sector = "FOREST" if p.authority == "FP" else (p.sector or suggested)
    row = pd.DataFrame([{
        "log_land": np.log1p(p.land_ha), "log_cost": np.log1p(p.cost_lakhs),
        "log_forest": np.log1p(p.forest_ha), "month": p.month, "authority": p.authority,
        "sector": sector, "state_code": p.state_code, "proposal_type": p.proposal_type,
        "shape": p.shape, "violation": "YES" if p.violation else "NO",
        "litigation": "YES" if p.litigation else "NO", "text": p.description}])
    risk = float(_load("rejection.joblib").predict_proba(row)[0, 1])
    rates, cards = _load("approval_rates.json"), _load("model_cards.json")
    local = rates.get(f"{p.state_code}|{sector}", {})
    approval = {}
    for h in ("180", "365"):
        enough = h in local and local[h][1] >= 30
        rate, n = local[h] if enough else rates["all"][h]
        approval[h] = {"rate": rate, "past_cases": n,
                       "basis": "same state and sector" if enough else "all India (too few local cases)"}
    base = cards["rejection_risk"]["rare_class_prevalence"]
    return {"sector": sector, "suggested_sector": suggested, "approval_within_days": approval,
            "rejection_risk": round(risk, 4), "average_rejection_rate": base,
            "review_flag": risk > 2 * base, "note": NOTE}
