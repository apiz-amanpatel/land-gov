import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services.cadastral import SOURCE_ATTRIBUTION, has_cadastral_fields, has_table

router = APIRouter(prefix="/spatial", tags=["spatial"])

FULL_DISPUTE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL"}
SUMMARY_DISPUTE_ROLES = {"RESEARCHER", "INSTITUTE"}


class GeometryIntersectRequest(BaseModel):
    geometry: dict[str, Any] = Field(..., description="GeoJSON Polygon or LineString")


class CorridorRoute(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    coordinates: list[list[float]] = Field(..., min_length=2)


class CorridorRequest(BaseModel):
    buffer_meters: float = Field(default=150.0, gt=10.0, le=5000.0)
    routes: list[CorridorRoute] = Field(..., min_length=1, max_length=3)


def _validate_geojson_geom(geom: dict[str, Any]) -> str:
    gtype = geom.get("type")
    if gtype not in {"Polygon", "LineString"} or "coordinates" not in geom:
        raise HTTPException(status_code=422, detail="Expected GeoJSON Polygon or LineString")
    return json.dumps(geom)


@router.post("/intersect")
async def intersect_geometry(
    payload: GeometryIntersectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    geojson_str = _validate_geojson_geom(payload.geometry)
    sql = text(
        """
        WITH drawn AS (
            SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS g
        )
        SELECT
            p.ulpin,
            p.label,
            p.village,
            p.survey_number,
            p.land_use,
            p.area_hectares,
            p.owner_count,
            p.cadastral_verified,
            p.dispute_flag,
            ST_Area(drawn.g::geography) / 10000.0 AS drawn_area_ha,
            ST_Length(drawn.g::geography) AS drawn_length_m
        FROM land_parcels p
        CROSS JOIN drawn
        WHERE ST_IsValid(drawn.g)
          AND ST_Intersects(p.geometry, drawn.g)
        ORDER BY p.ulpin ASC
        LIMIT 500
        """
    )
    rows = (await db.execute(sql, {"gj": geojson_str})).mappings().all()

    can_see_summary = current_user.role in (FULL_DISPUTE_ROLES | SUMMARY_DISPUTE_ROLES)
    items = []
    for r in rows:
        item: dict[str, Any] = {
            "ulpin": r["ulpin"],
            "label": r["label"],
            "village": r["village"],
            "survey_number": r["survey_number"],
            "land_use": r["land_use"],
            "area_hectares": float(r["area_hectares"]),
            "owner_count": int(r["owner_count"]),
            "cadastral_verified": bool(r["cadastral_verified"]),
        }
        if can_see_summary:
            item["dispute_flag"] = bool(r["dispute_flag"])
        items.append(item)

    drawn_area_ha = float(rows[0]["drawn_area_ha"]) if rows else 0.0
    drawn_length_m = float(rows[0]["drawn_length_m"]) if rows else 0.0
    return {
        "count": len(items),
        "drawn_area_hectares": round(drawn_area_ha, 4),
        "drawn_length_meters": round(drawn_length_m, 2),
        "parcels": items,
    }


@router.post("/corridor")
async def analyze_corridors(
    payload: CorridorRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    can_see_summary = current_user.role in (FULL_DISPUTE_ROLES | SUMMARY_DISPUTE_ROLES)
    use_real = await has_cadastral_fields(db)
    use_real_cases = use_real and await has_table(db, "field_court_cases")
    comparisons = []

    for route in payload.routes:
        line_gj = json.dumps({"type": "LineString", "coordinates": route.coordinates})
        if use_real:
            sql = text(
                """
                WITH route_geom AS (
                    SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS g
                ),
                buf AS (
                    SELECT ST_Buffer(g::geography, :buf_m)::geometry AS g
                    FROM route_geom
                )
                SELECT
                    COUNT(*) AS affected_parcels,
                    COALESCE(SUM(cf.area_ha), 0) AS total_area_ha,
                    COUNT(cf.pressure) AS farmland_parcels,
                    COALESCE(SUM(CASE WHEN cf.pressure >= 0.2 THEN 1 ELSE 0 END), 0) AS high_pressure_parcels,
                    AVG(cf.pressure) AS avg_pressure
                FROM cadastral_fields cf
                CROSS JOIN buf
                WHERE ST_Intersects(cf.geometry, buf.g)
                """
            )
            row = (await db.execute(sql, {"gj": line_gj, "buf_m": payload.buffer_meters})).mappings().one()

            sample_rows = (
                await db.execute(
                    text(
                        """
                        WITH route_geom AS (
                            SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS g
                        ),
                        buf AS (
                            SELECT ST_Buffer(g::geography, :buf_m)::geometry AS g
                            FROM route_geom
                        )
                        SELECT cf.khasra_no, cf.village, cf.area_ha, cf.pressure
                        FROM cadastral_fields cf
                        CROSS JOIN buf
                        WHERE ST_Intersects(cf.geometry, buf.g)
                        ORDER BY cf.pressure DESC NULLS LAST, cf.area_ha DESC
                        LIMIT 5
                        """
                    ),
                    {"gj": line_gj, "buf_m": payload.buffer_meters},
                )
            ).mappings().all()

            entry: dict[str, Any] = {
                "route_name": route.name,
                "buffer_meters": payload.buffer_meters,
                "data_source": "REAL",
                "source_table": "cadastral_fields",
                "affected_parcels": int(row["affected_parcels"]),
                "total_area_hectares": round(float(row["total_area_ha"]), 3),
                "total_owners": None,
                "farmland_parcels": int(row["farmland_parcels"]),
                "high_pressure_parcels": int(row["high_pressure_parcels"]),
                "avg_pressure": round(float(row["avg_pressure"]), 4) if row["avg_pressure"] is not None else None,
                "sample_khasras": [
                    {
                        "khasra_no": s["khasra_no"],
                        "village": s["village"],
                        "area_ha": round(float(s["area_ha"] or 0.0), 3),
                        "pressure": round(float(s["pressure"]), 3) if s["pressure"] is not None else None,
                    }
                    for s in sample_rows
                ],
            }
            if can_see_summary:
                disputed_count = 0
                if use_real_cases:
                    disputed_count = int(
                        (
                            await db.execute(
                                text(
                                    """
                                    WITH route_geom AS (
                                        SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS g
                                    ),
                                    buf AS (
                                        SELECT ST_Buffer(g::geography, :buf_m)::geometry AS g
                                        FROM route_geom
                                    )
                                    SELECT COUNT(DISTINCT cf.ulpin)
                                    FROM cadastral_fields cf
                                    JOIN field_court_cases fcc ON fcc.ulpin = cf.ulpin AND UPPER(fcc.status) = 'PENDING'
                                    CROSS JOIN buf
                                    WHERE ST_Intersects(cf.geometry, buf.g)
                                    """
                                ),
                                {"gj": line_gj, "buf_m": payload.buffer_meters},
                            )
                        ).scalar()
                        or 0
                    )
                entry["disputed_parcels"] = disputed_count
                entry["advisory_dhi_sum"] = None
            comparisons.append(entry)
            continue

        sql = text(
            """
            WITH route_geom AS (
                SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS g
            ),
            buf AS (
                SELECT ST_Buffer(g::geography, :buf_m)::geometry AS g
                FROM route_geom
            )
            SELECT
                COUNT(p.parcel_id) AS affected_parcels,
                COALESCE(SUM(p.area_hectares), 0) AS total_area_ha,
                COALESCE(SUM(p.owner_count), 0) AS total_owners,
                COALESCE(SUM(CASE WHEN p.dispute_flag THEN 1 ELSE 0 END), 0) AS disputed_parcels,
                COALESCE(
                    SUM(
                        0.5 * (CASE WHEN p.dispute_flag THEN 1.0 ELSE 0.0 END / GREATEST(p.area_hectares, 0.01))
                        + 0.3 * (CASE WHEN p.cadastral_verified THEN 0.0 ELSE 1.0 END)
                        + 0.2 * LN(1.0 + GREATEST(p.owner_count, 1))
                    ),
                    0
                ) AS advisory_dhi_sum
            FROM land_parcels p
            CROSS JOIN buf
            WHERE ST_Intersects(p.geometry, buf.g)
            """
        )
        row = (
            await db.execute(sql, {"gj": line_gj, "buf_m": payload.buffer_meters})
        ).mappings().one()

        entry = {
            "route_name": route.name,
            "buffer_meters": payload.buffer_meters,
            "data_source": "DEMO",
            "source_table": "land_parcels",
            "affected_parcels": int(row["affected_parcels"]),
            "total_area_hectares": round(float(row["total_area_ha"]), 3),
            "total_owners": int(row["total_owners"]),
        }
        if can_see_summary:
            entry["disputed_parcels"] = int(row["disputed_parcels"])
            entry["advisory_dhi_sum"] = round(float(row["advisory_dhi_sum"]), 3)
        comparisons.append(entry)

    return {
        "source_table": "cadastral_fields" if use_real else "land_parcels",
        "data_source": "REAL" if use_real else "DEMO",
        "routes": comparisons,
        "disclaimer": (
            f"Computed over real Indore khasra boundaries. {SOURCE_ATTRIBUTION} "
            "Owner counts are not stored in this research copy. Advisory estimation only."
            if use_real
            else "Demo parcels used (load real khasras with load_cadastral). Advisory estimation only; requires human expert verification."
        ),
    }
