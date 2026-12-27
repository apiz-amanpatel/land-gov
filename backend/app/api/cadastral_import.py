"""Cadastral GeoJSON / Shapefile Importer & Village+Khasra Search (Indore District)."""

import io
import json
import uuid
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services.cadastral import (
    SOURCE_ATTRIBUTION,
    get_dispute_info_for_ulpin,
    land_cover_info,
    search_cadastral_fields,
)

router = APIRouter(prefix="/parcels", tags=["cadastral-import"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}


class ImportCommitRequest(BaseModel):
    features: list[dict[str, Any]] = Field(..., min_length=1)
    source_srid: int = Field(default=4326, ge=2000, le=999999)
    data_source: str = Field(default="Digitized Village Cadastral Map", max_length=128)


def _extract_features_from_upload(filename: str, raw_bytes: bytes) -> list[dict[str, Any]]:
    lower = filename.lower()
    if lower.endswith(".geojson") or lower.endswith(".json"):
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid JSON/GeoJSON: {exc}") from exc
        if payload.get("type") == "FeatureCollection":
            return payload.get("features", [])
        if payload.get("type") == "Feature":
            return [payload]
        raise HTTPException(status_code=422, detail="GeoJSON must be a Feature or FeatureCollection.")

    if lower.endswith(".zip"):
        try:
            import shapefile  # pyshp (optional)
        except ImportError as exc:
            raise HTTPException(
                status_code=422,
                detail="Shapefile (.zip) import requires pyshp. Export as GeoJSON from QGIS or install pyshp.",
            ) from exc
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
            shp_name = next((n for n in zf.namelist() if n.lower().endswith(".shp")), None)
            dbf_name = next((n for n in zf.namelist() if n.lower().endswith(".dbf")), None)
            if not shp_name or not dbf_name:
                raise HTTPException(status_code=422, detail="ZIP must contain .shp and .dbf files.")
            reader = shapefile.Reader(
                shp=io.BytesIO(zf.read(shp_name)),
                dbf=io.BytesIO(zf.read(dbf_name)),
            )
            geo = reader.__geo_interface__
            return geo.get("features", [])
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Failed to parse Shapefile ZIP: {exc}") from exc

    raise HTTPException(status_code=422, detail="Unsupported file format. Upload .geojson, .json, or zipped .shp (.zip).")


@router.post("/import/preview")
async def preview_cadastral_import(
    file: UploadFile = File(...),
    source_srid: int = Form(4326),
    default_village: str = Form("Indore"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "PUBLIC":
        raise HTTPException(status_code=403, detail="Public users cannot import cadastral data.")

    raw = await file.read()
    features = _extract_features_from_upload(file.filename or "upload.geojson", raw)
    if not features:
        raise HTTPException(status_code=422, detail="No features found in uploaded file.")

    valid_features: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for idx, feat in enumerate(features):
        geom = feat.get("geometry")
        props = feat.get("properties") or {}
        if not geom or geom.get("type") not in {"Polygon", "MultiPolygon"}:
            rejected.append({"index": idx, "reason": "Geometry must be Polygon or MultiPolygon."})
            continue

        geom_json = json.dumps(geom)
        row = (
            await db.execute(
                text(
                    """
                    WITH raw_g AS (
                        SELECT ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(:g), :srid), 4326) AS g4326
                    )
                    SELECT
                        ST_IsValid(g4326) AS is_valid,
                        ST_IsValidReason(g4326) AS reason,
                        ST_AsGeoJSON(g4326) AS geojson_4326,
                        ROUND((ST_Area(g4326::geography) / 10000.0)::numeric, 4) AS area_ha,
                        EXISTS (
                            SELECT 1 FROM land_parcels lp
                            WHERE ST_Intersects(lp.geometry, g4326)
                              AND ST_Area(ST_Intersection(lp.geometry, g4326)::geography) > 1.0
                        ) AS overlaps_existing
                    FROM raw_g
                    """
                ),
                {"g": geom_json, "srid": source_srid},
            )
        ).mappings().first()

        if not row or not row["is_valid"]:
            rejected.append({"index": idx, "reason": f"Invalid geometry: {row['reason'] if row else 'parse error'}"})
            continue
        if row["overlaps_existing"]:
            rejected.append({"index": idx, "reason": "Overlaps an existing registered parcel."})
            continue

        khasra = str(props.get("khasra_number") or props.get("khasra") or props.get("survey_number") or f"IMP-{idx + 1}")
        village = str(props.get("village") or default_village)
        ulpin = str(props.get("ulpin") or "").strip()
        land_use = str(props.get("land_use") or "AGRICULTURAL").upper()

        valid_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(row["geojson_4326"]),
                "properties": {
                    "khasra_number": khasra,
                    "village": village,
                    "ulpin": ulpin,
                    "land_use": land_use,
                    "area_hectares": float(row["area_ha"] or 0.0),
                    "verification_status": "VERIFIED" if ulpin else "PENDING",
                },
            }
        )

    return {
        "total_uploaded": len(features),
        "valid_count": len(valid_features),
        "rejected_count": len(rejected),
        "rejected": rejected,
        "preview_geojson": {"type": "FeatureCollection", "features": valid_features},
    }


@router.post("/import/commit")
async def commit_cadastral_import(
    payload: ImportCommitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "PUBLIC":
        raise HTTPException(status_code=403, detail="Public users cannot commit cadastral data.")

    saved = 0
    skipped = 0
    for feat in payload.features:
        geom = feat.get("geometry")
        props = feat.get("properties") or {}
        if not geom:
            skipped += 1
            continue

        geom_json = json.dumps(geom)
        khasra = str(props.get("khasra_number") or "UNKNOWN")
        village = str(props.get("village") or "Indore")
        ulpin_val = str(props.get("ulpin") or "").strip()
        # Keep unique constraint happy if ULPIN is blank by storing a blank-safe placeholder or provided ULPIN
        db_ulpin = ulpin_val if ulpin_val else f"UNKN-{uuid.uuid4().hex[:9].upper()}"
        land_use = str(props.get("land_use") or "AGRICULTURAL").upper()

        res = await db.execute(
            text(
                """
                WITH g AS (
                    SELECT ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(:g), :srid), 4326) AS geom
                )
                INSERT INTO land_parcels (
                    ulpin, state_code, district, village, survey_number,
                    khasra_number, land_use, area_hectares, owner_count,
                    cadastral_verified, verification_status, data_source, is_demo, geometry
                )
                SELECT
                    :ulpin, 'MP', 'Indore', :village, :khasra,
                    :khasra, :land_use,
                    ROUND((ST_Area(g.geom::geography) / 10000.0)::numeric, 4),
                    1,
                    :verified, :vstatus, :source, FALSE, g.geom
                FROM g
                WHERE ST_IsValid(g.geom)
                  AND NOT EXISTS (
                      SELECT 1 FROM land_parcels lp
                      WHERE ST_Intersects(lp.geometry, g.geom)
                        AND ST_Area(ST_Intersection(lp.geometry, g.geom)::geography) > 1.0
                  )
                """
            ),
            {
                "g": geom_json,
                "srid": payload.source_srid,
                "ulpin": db_ulpin,
                "village": village,
                "khasra": khasra,
                "land_use": land_use,
                "verified": bool(ulpin_val),
                "vstatus": "VERIFIED" if ulpin_val else "UNVERIFIED",
                "source": payload.data_source,
            },
        )
        if res.rowcount and res.rowcount > 0:
            saved += 1
        else:
            skipped += 1

    await db.commit()
    return {"saved": saved, "skipped": skipped, "data_source": payload.data_source}


@router.get("/search")
async def search_registered_parcels(
    village: str | None = Query(default=None),
    khasra: str | None = Query(default=None),
    ulpin: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    masked = current_user.role in MASKED_ROLES

    # Prefer real Indore khasra fields (`cadastral_fields`) when available
    real_rows = await search_cadastral_fields(
        db,
        village=village,
        khasra=khasra,
        ulpin=ulpin,
        limit=limit,
    )
    if real_rows:
        features = []
        for r in real_rows:
            lc_label, coarse_use = land_cover_info(r["land_cover_2016_19"])
            ulpin_val = str(r["ulpin"] or "")
            props: dict[str, Any] = {
                "ulpin": ulpin_val,
                "khasra_number": r["khasra_no"],
                "survey_number": r["khasra_no"],
                "village": r["village"],
                "village_code": r["village_code"],
                "tehsil": r["tehsil"],
                "district": "Indore",
                "state_code": "MP",
                "land_use": coarse_use,
                "land_cover_2016_19": r["land_cover_2016_19"],
                "land_cover_label": lc_label,
                "area_hectares": float(r["area_ha"] or 0.0),
                "building_share_2023": float(r["building_share_2023"] or 0.0),
                "pressure": float(r["pressure"]) if r["pressure"] is not None else None,
                "owner_count": 0,
                "cadastral_verified": True,
                "verification_status": "RESEARCH_COPY",
                "data_source": SOURCE_ATTRIBUTION,
                "is_demo": False,
                "badge": "REAL",
            }
            if masked:
                props["cases_masked"] = True
                props["mask_reason"] = "hidden for your role"
            else:
                dispute_info = (
                    await get_dispute_info_for_ulpin(db, ulpin_val, current_user.role)
                    if ulpin_val
                    else {"pending_count": 0}
                )
                props["cases_masked"] = False
                props["pending_cases"] = dispute_info["pending_count"]
            features.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(r["geom_json"]),
                    "properties": props,
                }
            )
        return {"type": "FeatureCollection", "source_table": "cadastral_fields", "features": features}

    conditions = ["1=1"]
    params: dict[str, Any] = {"limit": limit}
    if village:
        conditions.append("LOWER(lp.village) LIKE LOWER(:village)")
        params["village"] = f"%{village.strip()}%"
    if khasra:
        conditions.append("LOWER(COALESCE(lp.khasra_number, lp.survey_number)) LIKE LOWER(:khasra)")
        params["khasra"] = f"%{khasra.strip()}%"
    if ulpin:
        conditions.append("LOWER(lp.ulpin) LIKE LOWER(:ulpin)")
        params["ulpin"] = f"%{ulpin.strip()}%"

    where_sql = " AND ".join(conditions)
    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    lp.ulpin, lp.village, COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.land_use, lp.area_hectares, lp.owner_count,
                    lp.cadastral_verified,
                    COALESCE(lp.verification_status, 'DEMO_BOUNDARY') AS verification_status,
                    COALESCE(lp.data_source, 'DEMO BOUNDARY') AS data_source,
                    COALESCE(lp.is_demo, TRUE) AS is_demo,
                    ST_AsGeoJSON(lp.geometry) AS geometry_json,
                    (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                FROM land_parcels lp
                WHERE {where_sql}
                ORDER BY lp.village, khasra_number
                LIMIT :limit
                """
            ),
            params,
        )
    ).mappings().all()

    masked = current_user.role in MASKED_ROLES
    features = []
    for r in rows:
        ulpin_display = "" if str(r["ulpin"]).startswith("UNKN-") else r["ulpin"]
        props: dict[str, Any] = {
            "ulpin": ulpin_display,
            "khasra_number": r["khasra_number"],
            "village": r["village"],
            "district": "Indore",
            "state_code": "MP",
            "land_use": r["land_use"],
            "area_hectares": float(r["area_hectares"]),
            "owner_count": int(r["owner_count"]),
            "cadastral_verified": bool(r["cadastral_verified"]),
            "verification_status": r["verification_status"],
            "data_source": r["data_source"],
            "is_demo": bool(r["is_demo"]),
        }
        if masked:
            props["cases_masked"] = True
            props["mask_reason"] = "hidden for your role"
        else:
            props["cases_masked"] = False
            props["pending_cases"] = int(r["pending_cases"] or 0)
        features.append(
            {
                "type": "Feature",
                "geometry": json.loads(r["geometry_json"]),
                "properties": props,
            }
        )

    return {"type": "FeatureCollection", "features": features}
