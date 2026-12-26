from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.document import Document
from app.models.parcel import CourtCase, LandParcel
from app.models.simulation import SimulationRun
from app.models.user import User
from app.schemas.dashboard import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DISPUTE_VISIBLE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL", "RESEARCHER", "INSTITUTE"}


@router.get("/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummary:
    parcels_count = int(
        (await db.execute(select(func.count(LandParcel.parcel_id)))).scalar_one()
    )

    pending_cases: int | None = None
    if current_user.role in DISPUTE_VISIBLE_ROLES:
        pending_cases = int(
            (
                await db.execute(
                    select(func.count(CourtCase.case_id)).where(
                        CourtCase.status == "PENDING"
                    )
                )
            ).scalar_one()
        )

    doc_stmt = select(func.count(Document.doc_id))
    if current_user.role == "PUBLIC":
        doc_stmt = doc_stmt.where(Document.is_public.is_(True))
    documents_count = int((await db.execute(doc_stmt)).scalar_one())

    runs_by_me = int(
        (
            await db.execute(
                select(func.count(SimulationRun.run_id)).where(
                    SimulationRun.user_id == current_user.user_id
                )
            )
        ).scalar_one()
    )

    return DashboardSummary(
        parcels=parcels_count,
        pending_cases=pending_cases,
        documents=documents_count,
        runs_by_me=runs_by_me,
    )
