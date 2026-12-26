from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.document import Document
from app.models.parcel import CourtCase, LandParcel
from app.models.simulation import SimulationRun
from app.models.user import User
from app.schemas.dashboard import CategoryCount, DashboardSummary, LandUseStat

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
    total_area = float(
        (await db.execute(select(func.coalesce(func.sum(LandParcel.area_hectares), 0)))).scalar_one()
    )

    pending_cases: int | None = None
    dispute_breakdown: list[CategoryCount] = []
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
        disp_rows = (
            await db.execute(
                select(LandParcel.dispute_flag, func.count(LandParcel.parcel_id))
                .group_by(LandParcel.dispute_flag)
            )
        ).all()
        for flag, cnt in disp_rows:
            dispute_breakdown.append(
                CategoryCount(name="Disputed" if flag else "Clear", count=int(cnt))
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

    lu_rows = (
        await db.execute(
            select(
                LandParcel.land_use,
                func.count(LandParcel.parcel_id),
                func.coalesce(func.sum(LandParcel.area_hectares), 0),
            )
            .group_by(LandParcel.land_use)
            .order_by(func.count(LandParcel.parcel_id).desc())
        )
    ).all()
    land_use_breakdown = [
        LandUseStat(land_use=str(lu), count=int(cnt), area_hectares=round(float(area), 2))
        for lu, cnt, area in lu_rows
    ]

    ver_rows = (
        await db.execute(
            select(LandParcel.cadastral_verified, func.count(LandParcel.parcel_id))
            .group_by(LandParcel.cadastral_verified)
        )
    ).all()
    verification_breakdown = [
        CategoryCount(name="Verified" if v else "Unverified", count=int(cnt))
        for v, cnt in ver_rows
    ]

    return DashboardSummary(
        parcels=parcels_count,
        pending_cases=pending_cases,
        documents=documents_count,
        runs_by_me=runs_by_me,
        total_area_hectares=round(total_area, 2),
        land_use_breakdown=land_use_breakdown,
        dispute_breakdown=dispute_breakdown,
        verification_breakdown=verification_breakdown,
    )
