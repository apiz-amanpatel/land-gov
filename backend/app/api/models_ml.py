"""Phase E: Survival Analysis ML API (Model Card, Predictions, SHAP, Similar Cases & Admin Retrain)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models.user import User
from app.services.survival_model import (
    load_model_card,
    predict_survival,
    train_survival_model,
)

router = APIRouter(prefix="/models/survival", tags=["ml-models"])


class SurvivalPredictRequest(BaseModel):
    sector: str = Field(default="Mining of minerals", max_length=200)
    category: str = Field(default="B2", max_length=40)
    land_area_ha: float = Field(default=1.5, ge=0.0, le=100000.0)
    forest_area_ha: float = Field(default=0.0, ge=0.0, le=100000.0)
    cost_lakhs: float = Field(default=50.0, ge=0.0, le=10_000_000.0)
    sub_district: str = Field(default="Indore", max_length=120)
    district: str = Field(default="Indore", max_length=120)
    org_type: str = Field(default="Private Limited", max_length=160)
    application_date: date | None = None


@router.get("/card")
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


@router.post("/predict")
async def run_survival_prediction(
    payload: SurvivalPredictRequest,
    _user: User = Depends(get_current_user),
):
    try:
        return predict_survival(payload.model_dump(mode="json"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/retrain")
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
