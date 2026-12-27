from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.analytics import SavedScenario
from app.models.simulation import SimulationRun
from app.models.user import User

router = APIRouter(prefix="/scenarios", tags=["scenarios"])

SIMULATION_ROLES = ("POLICYMAKER", "RESEARCHER", "GOVT_OFFICIAL", "INSTITUTE")


class ScenarioCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    model: str = Field(..., pattern="^(DHI|DIVERSION)$")
    parameters: dict[str, Any] = Field(...)
    last_run_id: UUID | None = None


@router.get("")
async def list_scenarios(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(SavedScenario)
            .where(SavedScenario.user_id == current_user.user_id)
            .order_by(SavedScenario.updated_at.desc())
            .limit(100)
        )
    ).scalars().all()

    out = []
    for s in rows:
        last_result = None
        last_status = None
        if s.last_run_id:
            run = (
                await db.execute(
                    select(SimulationRun).where(SimulationRun.run_id == s.last_run_id)
                )
            ).scalar_one_or_none()
            if run:
                last_status = run.status
                last_result = run.result
        out.append(
            {
                "scenario_id": str(s.scenario_id),
                "name": s.name,
                "description": s.description,
                "model": s.model,
                "parameters": s.parameters,
                "last_run_id": str(s.last_run_id) if s.last_run_id else None,
                "last_status": last_status,
                "last_result": last_result,
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat(),
            }
        )
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_scenario(
    payload: ScenarioCreate,
    current_user: User = Depends(require_roles(*SIMULATION_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    scenario = SavedScenario(
        user_id=current_user.user_id,
        name=payload.name,
        description=payload.description,
        model=payload.model,
        parameters=payload.parameters,
        last_run_id=payload.last_run_id,
    )
    db.add(scenario)
    await db.commit()
    await db.refresh(scenario)
    return {
        "scenario_id": str(scenario.scenario_id),
        "name": scenario.name,
        "description": scenario.description,
        "model": scenario.model,
        "parameters": scenario.parameters,
        "last_run_id": str(scenario.last_run_id) if scenario.last_run_id else None,
        "created_at": scenario.created_at.isoformat(),
    }


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scenario(
    scenario_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    scenario = (
        await db.execute(
            select(SavedScenario).where(
                SavedScenario.scenario_id == scenario_id,
                SavedScenario.user_id == current_user.user_id,
            )
        )
    ).scalar_one_or_none()
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    await db.delete(scenario)
    await db.commit()
