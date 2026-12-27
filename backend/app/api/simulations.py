from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.parcel import LandParcel
from app.services.cadastral import has_cadastral_fields
from app.models.simulation import RunParcel, SimulationRun
from app.models.user import User
from app.models.workspace import WorkspaceMember
from app.schemas.simulation import (
    DHISimulationRequest,
    DiversionSimulationRequest,
    SimulationQueuedResponse,
    SimulationRunOut,
)
from workers.tasks import run_simulation_task

router = APIRouter(prefix="/simulations", tags=["simulations"])

SIMULATION_ROLES = {"RESEARCHER", "POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE"}


def _require_simulation_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admins cannot run simulations",
        )
    if current_user.role not in SIMULATION_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not permitted to run simulations",
        )
    return current_user


async def _validate_workspace_write(
    db: AsyncSession, workspace_id: UUID | None, user_id: UUID
) -> None:
    if workspace_id is None:
        return
    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    member = res.scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    if member.member_role not in ("OWNER", "EDITOR"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="OWNER or EDITOR workspace membership required",
        )


async def _resolve_parcels(db: AsyncSession, ulpins: list[str]) -> tuple[list[LandParcel], list[str]]:
    unique_ulpins = list(dict.fromkeys(ulpins))
    res = await db.execute(
        select(LandParcel).where(LandParcel.ulpin.in_(unique_ulpins))
    )
    found = list(res.scalars().all())
    found_set = {p.ulpin for p in found}
    remaining = [u for u in unique_ulpins if u not in found_set]

    real_found: list[str] = []
    if remaining and await has_cadastral_fields(db):
        field_res = await db.execute(
            text("SELECT DISTINCT ulpin FROM cadastral_fields WHERE ulpin = ANY(:u)"),
            {"u": remaining},
        )
        real_found_set = {str(r[0]) for r in field_res.all()}
        real_found = [u for u in remaining if u in real_found_set]
        remaining = [u for u in remaining if u not in real_found_set]

    if remaining:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown parcel ULPIN(s): {', '.join(remaining)}",
        )
    return found, real_found


async def _create_and_enqueue(
    db: AsyncSession,
    user: User,
    model: str,
    ulpins: list[str],
    parameters: dict,
    workspace_id: UUID | None,
) -> SimulationQueuedResponse:
    await _validate_workspace_write(db, workspace_id, user.user_id)
    parcels, real_ulpins = await _resolve_parcels(db, ulpins)

    run_params = {**parameters}
    if real_ulpins:
        run_params["real_field_ulpins"] = real_ulpins

    run = SimulationRun(
        user_id=user.user_id,
        workspace_id=workspace_id,
        model=model,
        status="QUEUED",
        parameters=run_params,
    )
    db.add(run)
    await db.flush()

    for p in parcels:
        db.add(RunParcel(run_id=run.run_id, parcel_id=p.parcel_id))

    await log_audit(
        db,
        action=f"SIMULATION_{model}_QUEUED",
        user_id=user.user_id,
        entity="simulation_runs",
        entity_id=str(run.run_id),
        details={"parcel_count": len(parcels) + len(real_ulpins)},
    )
    await db.commit()

    try:
        run_simulation_task.delay(str(run.run_id))
    except Exception as exc:
        await db.execute(
            text(
                """
                UPDATE simulation_runs
                SET status = 'FAILED',
                    error = :error,
                    finished_at = :finished_at
                WHERE run_id = :run_id
                """
            ),
            {
                "run_id": run.run_id,
                "error": f"Broker unavailable: {exc}",
                "finished_at": datetime.now(timezone.utc),
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Simulation queue unavailable",
        ) from exc

    return SimulationQueuedResponse(run_id=run.run_id, status="QUEUED")


@router.post(
    "/diversion",
    response_model=SimulationQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_diversion_simulation(
    payload: DiversionSimulationRequest,
    current_user: User = Depends(_require_simulation_user),
    db: AsyncSession = Depends(get_db),
) -> SimulationQueuedResponse:
    return await _create_and_enqueue(
        db=db,
        user=current_user,
        model="DIVERSION",
        ulpins=payload.parcel_ulpins,
        parameters={
            "parcel_ulpins": payload.parcel_ulpins,
            "coefficients": payload.coefficients.model_dump(),
        },
        workspace_id=payload.workspace_id,
    )


@router.post(
    "/dhi",
    response_model=SimulationQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_dhi_simulation(
    payload: DHISimulationRequest,
    current_user: User = Depends(_require_simulation_user),
    db: AsyncSession = Depends(get_db),
) -> SimulationQueuedResponse:
    return await _create_and_enqueue(
        db=db,
        user=current_user,
        model="DHI",
        ulpins=payload.parcel_ulpins,
        parameters={
            "parcel_ulpins": payload.parcel_ulpins,
            "weights": payload.weights.model_dump(),
        },
        workspace_id=payload.workspace_id,
    )


@router.get("/{run_id}", response_model=SimulationRunOut)
async def get_simulation_run(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SimulationRun:
    res = await db.execute(
        select(SimulationRun).where(
            SimulationRun.run_id == run_id,
            SimulationRun.user_id == current_user.user_id,
        )
    )
    run = res.scalar_one_or_none()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation run not found",
        )
    return run
