from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/parcels", tags=["proximity"])


@router.get("/{ulpin}/proximity")
async def get_parcel_proximity(
    ulpin: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    exists = (
        await db.execute(
            text("SELECT parcel_id FROM land_parcels WHERE ulpin = :u"),
            {"u": ulpin},
        )
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=404, detail="Parcel not found")

    sql = text(
        """
        WITH target AS (
            SELECT geometry::geography AS g
            FROM land_parcels
            WHERE ulpin = :u
        )
        SELECT
            layer_type,
            MIN(ST_Distance(geometry::geography, (SELECT g FROM target))) AS distance_meters
        FROM spatial_layers
        WHERE layer_type IN ('ROAD', 'CANAL', 'WATER_BODY', 'PUBLIC_FACILITY')
        GROUP BY layer_type
        """
    )
    rows = (await db.execute(sql, {"u": ulpin})).mappings().all()
    distances = {r["layer_type"]: round(float(r["distance_meters"]), 1) for r in rows}
    return {
        "ulpin": ulpin,
        "nearest_meters": {
            "road": distances.get("ROAD"),
            "canal": distances.get("CANAL"),
            "water_body": distances.get("WATER_BODY"),
            "public_facility": distances.get("PUBLIC_FACILITY"),
        },
    }
