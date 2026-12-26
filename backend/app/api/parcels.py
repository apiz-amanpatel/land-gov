import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.user import User
from app.schemas.parcel import (
    ParcelCreateFeature,
    ParcelFeature,
    ParcelFeatureCollection,
)
from app.services.geo import parse_bbox, validate_geometry_in_db

router = APIRouter(prefix="/parcels", tags=["parcels"])

FULL_DISPUTE_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL"}
SUMMARY_DISPUTE_ROLES = {"RESEARCHER", "INSTITUTE"}


def _build_parcel_feature(
    row: dict[str, Any],
    cases: list[dict[str, str]],
    role: str,
) -> ParcelFeature:
    props: dict[str, Any] = {
        "ulpin": row["ulpin"],
        "label": row["label"],
        "state_code": row["state_code"],
        "district": row["district"],
        "village": row["village"],
        "survey_number": row["survey_number"],
        "land_use": row["land_use"],
        "area_hectares": float(row["area_hectares"]),
        "owner_count": int(row["owner_count"]),
        "cadastral_verified": bool(row["cadastral_verified"]),
    }

    if role in FULL_DISPUTE_ROLES:
        pending_cases = sum(1 for c in cases if c["status"] == "PENDING")
        props["dispute_flag"] = bool(row["dispute_flag"])
        props["pending_cases"] = pending_cases
        props["cases"] = cases
    elif role in SUMMARY_DISPUTE_ROLES:
        pending_cases = sum(1 for c in cases if c["status"] == "PENDING")
        props["dispute_flag"] = bool(row["dispute_flag"])
        props["pending_cases"] = pending_cases
    # PUBLIC and INDUSTRY_EXPERT: omit dispute_flag, pending_cases, and cases

    return ParcelFeature(
        type="Feature",
        geometry=json.loads(row["geojson"]),
        properties=props,
    )


@router.get("", response_model=ParcelFeatureCollection)
async def list_parcels(
    bbox: str = Query(..., description="minLon,minLat,maxLon,maxLat in EPSG:4326"),
    limit: int = Query(default=500, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParcelFeatureCollection:
    min_lon, min_lat, max_lon, max_lat = parse_bbox(bbox)

    parcel_sql = text(
        """
        SELECT
            p.parcel_id,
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
            ST_AsGeoJSON(p.geometry) AS geojson
        FROM land_parcels p
        WHERE p.geometry && ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
          AND ST_Intersects(
              p.geometry,
              ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
          )
        ORDER BY p.ulpin ASC
        LIMIT :limit
        """
    )
    res = await db.execute(
        parcel_sql,
        {
            "min_lon": min_lon,
            "min_lat": min_lat,
            "max_lon": max_lon,
            "max_lat": max_lat,
            "limit": limit,
        },
    )
    rows = [dict(r) for r in res.mappings().all()]

    cases_by_parcel: dict[Any, list[dict[str, str]]] = {}
    if rows and current_user.role in (FULL_DISPUTE_ROLES | SUMMARY_DISPUTE_ROLES):
        parcel_ids = [r["parcel_id"] for r in rows]
        cases_sql = text(
            """
            SELECT parcel_id, case_number, status
            FROM court_cases
            WHERE parcel_id = ANY(:parcel_ids)
            ORDER BY filing_date ASC, case_number ASC
            """
        )
        cases_res = await db.execute(cases_sql, {"parcel_ids": parcel_ids})
        for c in cases_res.mappings().all():
            cases_by_parcel.setdefault(c["parcel_id"], []).append(
                {"case_number": c["case_number"], "status": c["status"]}
            )

    features = [
        _build_parcel_feature(r, cases_by_parcel.get(r["parcel_id"], []), current_user.role)
        for r in rows
    ]
    return ParcelFeatureCollection(type="FeatureCollection", features=features)


@router.get("/{ulpin}", response_model=ParcelFeature)
async def get_parcel(
    ulpin: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParcelFeature:
    parcel_sql = text(
        """
        SELECT
            p.parcel_id,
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
            ST_AsGeoJSON(p.geometry) AS geojson
        FROM land_parcels p
        WHERE p.ulpin = :ulpin
        """
    )
    res = await db.execute(parcel_sql, {"ulpin": ulpin})
    row = res.mappings().one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parcel not found",
        )

    cases: list[dict[str, str]] = []
    if current_user.role in (FULL_DISPUTE_ROLES | SUMMARY_DISPUTE_ROLES):
        cases_sql = text(
            """
            SELECT case_number, status
            FROM court_cases
            WHERE parcel_id = :parcel_id
            ORDER BY filing_date ASC, case_number ASC
            """
        )
        cases_res = await db.execute(cases_sql, {"parcel_id": row["parcel_id"]})
        cases = [
            {"case_number": c["case_number"], "status": c["status"]}
            for c in cases_res.mappings().all()
        ]

    return _build_parcel_feature(dict(row), cases, current_user.role)


@router.post("", response_model=ParcelFeature, status_code=status.HTTP_201_CREATED)
async def create_parcel(
    payload: ParcelCreateFeature,
    current_user: User = Depends(require_roles("GOVT_OFFICIAL")),
    db: AsyncSession = Depends(get_db),
) -> ParcelFeature:
    props = payload.properties

    # Check duplicate ULPIN first
    dup_res = await db.execute(
        text("SELECT 1 FROM land_parcels WHERE ulpin = :ulpin"),
        {"ulpin": props.ulpin},
    )
    if dup_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Parcel with ULPIN {props.ulpin} already exists",
        )

    geojson_str = await validate_geometry_in_db(db, payload.geometry)

    insert_sql = text(
        """
        INSERT INTO land_parcels (
            ulpin, label, state_code, district, village, survey_number,
            land_use, area_hectares, owner_count, cadastral_verified,
            ndvi_degradation, dist_infra_km, circle_rate_var_pct,
            canal_irrigation, geometry
        ) VALUES (
            :ulpin, :label, :state_code, :district, :village, :survey_number,
            :land_use, :area_hectares, :owner_count, :cadastral_verified,
            :ndvi_degradation, :dist_infra_km, :circle_rate_var_pct,
            :canal_irrigation, ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326)
        )
        RETURNING
            parcel_id, ulpin, label, state_code, district, village,
            survey_number, land_use, area_hectares, owner_count,
            cadastral_verified, dispute_flag, ST_AsGeoJSON(geometry) AS geojson
        """
    )
    try:
        res = await db.execute(
            insert_sql,
            {
                "ulpin": props.ulpin,
                "label": props.label,
                "state_code": props.state_code,
                "district": props.district,
                "village": props.village,
                "survey_number": props.survey_number,
                "land_use": props.land_use,
                "area_hectares": props.area_hectares,
                "owner_count": props.owner_count,
                "cadastral_verified": props.cadastral_verified,
                "ndvi_degradation": props.ndvi_degradation,
                "dist_infra_km": props.dist_infra_km,
                "circle_rate_var_pct": props.circle_rate_var_pct,
                "canal_irrigation": props.canal_irrigation,
                "geojson": geojson_str,
            },
        )
        row = dict(res.mappings().one())
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Parcel conflict: {exc.orig}",
        ) from exc

    await log_audit(
        db,
        action="PARCEL_CREATE",
        user_id=current_user.user_id,
        entity="land_parcels",
        entity_id=str(row["parcel_id"]),
        details={"ulpin": row["ulpin"], "district": row["district"]},
    )
    await db.commit()

    return _build_parcel_feature(row, [], current_user.role)
