import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/layers", tags=["layers"])

ALLOWED_TYPES = {"VILLAGE_BOUNDARY", "ROAD", "CANAL", "WATER_BODY", "PUBLIC_FACILITY"}


@router.get("")
async def list_spatial_layers(
    layer_type: str | None = Query(default=None),
    bbox: str | None = Query(default=None, description="minx,miny,maxx,maxy"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if layer_type and layer_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid layer_type. Allowed: {sorted(ALLOWED_TYPES)}",
        )

    clauses = ["TRUE"]
    params: dict[str, Any] = {}
    if layer_type:
        clauses.append("layer_type = :lt")
        params["lt"] = layer_type

    if bbox:
        try:
            minx, miny, maxx, maxy = [float(x) for x in bbox.split(",")]
        except ValueError:
            raise HTTPException(status_code=422, detail="bbox must be minx,miny,maxx,maxy")
        clauses.append(
            "ST_Intersects(geometry, ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326))"
        )
        params.update({"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy})

    sql = f"""
        SELECT layer_id, layer_type, name, source, is_mock, properties, ST_AsGeoJSON(geometry) AS geom_json
        FROM spatial_layers
        WHERE {' AND '.join(clauses)}
        ORDER BY layer_type, name
        LIMIT 1000
    """
    rows = (await db.execute(text(sql), params)).mappings().all()

    features = [
        {
            "type": "Feature",
            "id": str(r["layer_id"]),
            "geometry": json.loads(r["geom_json"]),
            "properties": {
                "layer_type": r["layer_type"],
                "name": r["name"],
                "source": r["source"],
                "is_mock": r["is_mock"],
                **(r["properties"] or {}),
            },
        }
        for r in rows
    ]
    return {"type": "FeatureCollection", "features": features}
