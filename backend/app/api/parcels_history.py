from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/parcels", tags=["parcels-history"])


@router.get("/{ulpin}/history")
async def get_parcel_history(
    ulpin: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(
            text(
                """
                SELECT h.year, h.ndvi_mean, h.land_use, h.circle_rate_inr_sqm
                FROM parcel_ndvi_history h
                JOIN land_parcels p ON p.parcel_id = h.parcel_id
                WHERE p.ulpin = :ulpin
                ORDER BY h.year ASC
                """
            ),
            {"ulpin": ulpin},
        )
    ).mappings().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Parcel history not found")
    return [
        {
            "year": int(r["year"]),
            "ndvi_mean": float(r["ndvi_mean"]),
            "land_use": str(r["land_use"]),
            "circle_rate_inr_sqm": float(r["circle_rate_inr_sqm"]) if r["circle_rate_inr_sqm"] is not None else None,
        }
        for r in rows
    ]
