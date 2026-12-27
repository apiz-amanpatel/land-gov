import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(tags=["spatial-io"])

FULL_DISPUTE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL"}
SUMMARY_DISPUTE_ROLES = {"RESEARCHER", "INSTITUTE"}


class GeoJsonValidateRequest(BaseModel):
    geojson: dict[str, Any] = Field(..., description="GeoJSON FeatureCollection or Feature")


class ParcelExportRequest(BaseModel):
    ulpins: list[str] = Field(..., min_length=1, max_length=1000)
    format: str = Field(default="geojson", pattern="^(geojson|csv)$")


@router.post("/spatial/validate-geojson")
async def validate_geojson(
    payload: GeoJsonValidateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    gj = payload.geojson
    gtype = gj.get("type")
    if gtype == "FeatureCollection":
        features = gj.get("features") or []
    elif gtype == "Feature":
        features = [gj]
    else:
        raise HTTPException(
            status_code=422,
            detail="Expected a GeoJSON FeatureCollection or Feature.",
        )

    if len(features) > 500:
        raise HTTPException(status_code=422, detail="Maximum 500 features per validation request.")

    valid_features: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for idx, feat in enumerate(features):
        geom = feat.get("geometry")
        if not isinstance(geom, dict) or "type" not in geom or "coordinates" not in geom:
            errors.append({"index": idx, "error": "Missing or malformed geometry object."})
            continue

        try:
            row = (
                await db.execute(
                    text(
                        """
                        WITH g AS (
                            SELECT ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326) AS geom
                        )
                        SELECT
                            ST_IsValid(geom) AS is_valid,
                            ST_IsValidReason(geom) AS reason,
                            ST_Area(geom::geography) / 10000.0 AS area_ha
                        FROM g
                        """
                    ),
                    {"gj": json.dumps(geom)},
                )
            ).mappings().one()
        except Exception as exc:
            errors.append({"index": idx, "error": f"Invalid GeoJSON geometry: {exc}"})
            continue

        if not row["is_valid"]:
            errors.append({"index": idx, "error": str(row["reason"])})
        else:
            props = dict(feat.get("properties") or {})
            props["_validated_area_ha"] = round(float(row["area_ha"] or 0.0), 4)
            valid_features.append(
                {
                    "type": "Feature",
                    "geometry": geom,
                    "properties": props,
                }
            )

    return {
        "total": len(features),
        "valid_count": len(valid_features),
        "error_count": len(errors),
        "errors": errors,
        "preview": {"type": "FeatureCollection", "features": valid_features},
    }


@router.post("/spatial/export")
async def export_parcels(
    payload: ParcelExportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    p.ulpin,
                    p.label,
                    p.state_code,
                    p.district,
                    p.village,
                    p.survey_number,
                    p.land_use,
                    p.area_hectares,
                    p.owner_count,
                    p.cadastral_verified,
                    p.dispute_flag,
                    COUNT(c.case_id) FILTER (WHERE c.status = 'PENDING') AS pending_cases,
                    ST_AsGeoJSON(p.geometry) AS geojson
                FROM land_parcels p
                LEFT JOIN court_cases c ON c.parcel_id = p.parcel_id
                WHERE p.ulpin = ANY(:ulpins)
                GROUP BY p.parcel_id
                ORDER BY p.ulpin ASC
                """
            ),
            {"ulpins": payload.ulpins},
        )
    ).mappings().all()

    can_see_dispute = current_user.role in (FULL_DISPUTE_ROLES | SUMMARY_DISPUTE_ROLES)

    if payload.format == "csv":
        buf = io.StringIO()
        fieldnames = [
            "ulpin",
            "label",
            "state_code",
            "district",
            "village",
            "survey_number",
            "land_use",
            "area_hectares",
            "owner_count",
            "cadastral_verified",
        ]
        if can_see_dispute:
            fieldnames.extend(["dispute_flag", "pending_cases"])
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            item = {
                "ulpin": r["ulpin"],
                "label": r["label"] or "",
                "state_code": r["state_code"],
                "district": r["district"],
                "village": r["village"],
                "survey_number": r["survey_number"],
                "land_use": r["land_use"],
                "area_hectares": float(r["area_hectares"]),
                "owner_count": int(r["owner_count"]),
                "cadastral_verified": bool(r["cadastral_verified"]),
            }
            if can_see_dispute:
                item["dispute_flag"] = bool(r["dispute_flag"])
                item["pending_cases"] = int(r["pending_cases"] or 0)
            writer.writerow(item)
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=parcels_export.csv"},
        )

    features = []
    for r in rows:
        props: dict[str, Any] = {
            "ulpin": r["ulpin"],
            "label": r["label"],
            "state_code": r["state_code"],
            "district": r["district"],
            "village": r["village"],
            "survey_number": r["survey_number"],
            "land_use": r["land_use"],
            "area_hectares": float(r["area_hectares"]),
            "owner_count": int(r["owner_count"]),
            "cadastral_verified": bool(r["cadastral_verified"]),
        }
        if can_see_dispute:
            props["dispute_flag"] = bool(r["dispute_flag"])
            props["pending_cases"] = int(r["pending_cases"] or 0)
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(r["geojson"]),
                "properties": props,
            }
        )
    return {"type": "FeatureCollection", "features": features}


@router.get("/parcels/temporal")
async def get_temporal_snapshot(
    year: int = Query(..., ge=2015, le=2035),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                SELECT p.ulpin, h.year, h.ndvi_mean, h.land_use, h.circle_rate_inr_sqm
                FROM parcel_ndvi_history h
                JOIN land_parcels p ON p.parcel_id = h.parcel_id
                WHERE h.year = :yr
                ORDER BY p.ulpin ASC
                """
            ),
            {"yr": year},
        )
    ).mappings().all()
    return {
        "year": year,
        "count": len(rows),
        "records": [
            {
                "ulpin": r["ulpin"],
                "ndvi_mean": float(r["ndvi_mean"]),
                "land_use": str(r["land_use"]),
                "circle_rate_inr_sqm": float(r["circle_rate_inr_sqm"])
                if r["circle_rate_inr_sqm"] is not None
                else None,
            }
            for r in rows
        ],
    }
