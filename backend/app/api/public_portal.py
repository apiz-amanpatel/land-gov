"""Phase B: Unauthenticated Public Portal API (Indore District).

Rules:
- Zero owner names or personal data exposed publicly.
- Court cases / disputes always masked as "hidden for your role".
- Guideline value calculator uses ONLY uploaded published/indicative rates (never invents rates for missing villages).
- Redis rate limiting + honeypot spam protection on public write endpoints.
"""

import hashlib
import json
import secrets
from datetime import date, datetime, timezone
from typing import Any

import redis
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services.cadastral import (
    SOURCE_ATTRIBUTION,
    get_cadastral_field_report,
    land_cover_info,
    search_cadastral_fields,
)

router = APIRouter(prefix="/public", tags=["public-portal"])

PUBLIC_NOTICE = "Academic prototype — not an official government record."
RATE_UPLOAD_ROLES = {"GOVT_OFFICIAL", "POLICYMAKER", "INSTITUTE"}


def _get_redis_client() -> redis.Redis | None:
    try:
        return redis.Redis.from_url(settings.redis_url, decode_responses=True)
    except Exception:
        return None


def _enforce_public_rate_limit(request: Request, bucket_name: str, max_per_min: int = 10) -> None:
    r = _get_redis_client()
    if r is None:
        return
    ip = request.client.host if request.client else "unknown"
    try:
        bucket = int(datetime.now(timezone.utc).timestamp() // 60)
        key = f"rl:public:{bucket_name}:{ip}:{bucket}"
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, 120)
        count, _ = pipe.execute()
        if int(count) > max_per_min:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a minute and try again.",
                headers={"Retry-After": "60"},
            )
    except HTTPException:
        raise
    except Exception:
        return


def _check_honeypot(website_honeypot: str | None) -> None:
    if website_honeypot and website_honeypot.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Spam protection triggered.",
        )


def _hash_contact(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    return hashlib.sha256(raw.strip().lower().encode("utf-8")).hexdigest()


class GuidelineRateCreate(BaseModel):
    village: str = Field(..., min_length=2, max_length=120)
    land_use: str = Field(..., min_length=2, max_length=40)
    rate_per_sqm_inr: float = Field(..., gt=0)
    stamp_duty_pct: float = Field(..., ge=0, le=30)
    registration_fee_pct: float = Field(..., ge=0, le=15)
    effective_date: date
    source: str = Field(..., min_length=3, max_length=200)
    is_demo: bool = Field(default=False)


class CalculatorRequest(BaseModel):
    village: str = Field(..., min_length=1, max_length=120)
    land_use: str = Field(..., min_length=1, max_length=40)
    area_sqm: float = Field(..., gt=0, le=10_000_000)


class GrievanceCreate(BaseModel):
    request_type: str = Field(..., pattern="^(CORRECTION|GRIEVANCE|AFFECTED_CHECK)$")
    village: str = Field(..., min_length=2, max_length=120)
    khasra_number: str | None = Field(default=None, max_length=64)
    ulpin: str | None = Field(default=None, max_length=20)
    message: str = Field(..., min_length=10, max_length=2000)
    contact: str | None = Field(default=None, max_length=160)
    website: str | None = Field(default=None, description="Honeypot field — leave blank")


class WatchCreate(BaseModel):
    contact: str = Field(..., min_length=5, max_length=160)
    target_type: str = Field(..., pattern="^(PARCEL|VILLAGE)$")
    target_id: str = Field(..., min_length=2, max_length=120)
    website: str | None = Field(default=None, description="Honeypot field — leave blank")


@router.get("/parcels")
async def public_parcels_geojson(
    village: str | None = Query(default=None),
    khasra: str | None = Query(default=None),
    limit: int = Query(default=300, ge=1, le=600),
    source: str = Query(default="auto", pattern="^(auto|real|demo)$"),
    db: AsyncSession = Depends(get_db),
):
    """Public GeoJSON layer: prefers real `cadastral_fields` (zero owner PII), falls back to demo `land_parcels`."""
    if source in ("auto", "real"):
        real_rows = await search_cadastral_fields(
            db,
            village=village,
            khasra=khasra,
            limit=limit,
        )
        if real_rows:
            features = []
            for r in real_rows:
                lc_label, coarse_use = land_cover_info(r["land_cover_2016_19"])
                features.append(
                    {
                        "type": "Feature",
                        "geometry": json.loads(r["geom_json"]),
                        "properties": {
                            "ulpin": r["ulpin"],
                            "village": r["village"],
                            "village_code": r["village_code"],
                            "tehsil": r["tehsil"],
                            "khasra_number": r["khasra_no"],
                            "survey_number": r["khasra_no"],
                            "district": "Indore",
                            "state_code": "MP",
                            "land_use": coarse_use,
                            "land_cover_2016_19": r["land_cover_2016_19"],
                            "land_cover_label": lc_label,
                            "area_hectares": float(r["area_ha"] or 0.0),
                            "building_share_2023": float(r["building_share_2023"] or 0.0),
                            "pressure": float(r["pressure"]) if r["pressure"] is not None else None,
                            "cadastral_verified": True,
                            "verification_status": "RESEARCH_COPY",
                            "data_source": SOURCE_ATTRIBUTION,
                            "is_demo": False,
                            "badge": "REAL",
                            "cases_masked": True,
                            "mask_reason": "hidden for your role",
                        },
                    }
                )
            return {
                "type": "FeatureCollection",
                "source_table": "cadastral_fields",
                "notice": "Academic research copy — not an official government record. Owner names are not stored.",
                "features": features,
            }

    clauses: list[str] = []
    params: dict[str, Any] = {"limit": limit}
    if village and village.strip():
        clauses.append("LOWER(village) LIKE LOWER(:v)")
        params["v"] = f"%{village.strip()}%"
    if khasra and khasra.strip():
        clauses.append("LOWER(COALESCE(khasra_number, survey_number)) LIKE LOWER(:k)")
        params["k"] = f"%{khasra.strip()}%"
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    ulpin, village,
                    COALESCE(khasra_number, survey_number) AS khasra_number,
                    land_use, area_hectares, cadastral_verified,
                    COALESCE(verification_status, CASE WHEN cadastral_verified THEN 'DEMO_VERIFIED' ELSE 'DEMO_UNVERIFIED' END) AS verification_status,
                    COALESCE(data_source, 'DEMO BOUNDARY') AS data_source,
                    COALESCE(is_demo, TRUE) AS is_demo,
                    ST_AsGeoJSON(geometry) AS geom_json
                FROM land_parcels
                {where_sql}
                ORDER BY ulpin
                LIMIT :limit
                """
            ),
            params,
        )
    ).mappings().all()

    features = [
        {
            "type": "Feature",
            "geometry": json.loads(r["geom_json"]),
            "properties": {
                "ulpin": "" if str(r["ulpin"]).startswith("UNKN-") else r["ulpin"],
                "village": r["village"],
                "khasra_number": r["khasra_number"],
                "district": "Indore",
                "land_use": r["land_use"],
                "area_hectares": float(r["area_hectares"]),
                "cadastral_verified": bool(r["cadastral_verified"]),
                "verification_status": r["verification_status"],
                "data_source": r["data_source"],
                "badge": "DEMO" if r["is_demo"] else "REAL",
                "cases_masked": True,
                "mask_reason": "hidden for your role",
            },
        }
        for r in rows
    ]
    return {
        "type": "FeatureCollection",
        "source_table": "land_parcels",
        "notice": PUBLIC_NOTICE,
        "features": features,
    }


@router.get("/know-your-land")
async def know_your_land(
    ulpin: str | None = Query(default=None),
    village: str | None = Query(default=None),
    khasra: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Public Know Your Land lookup: prefers real `cadastral_fields`, falls back to demo `land_parcels` (zero PII)."""
    if not ulpin and not (village or khasra):
        raise HTTPException(status_code=400, detail="Provide ulpin, or village and/or khasra.")

    real_report = await get_cadastral_field_report(
        db,
        ulpin=ulpin,
        village=village,
        khasra=khasra,
        role="PUBLIC",
    )
    if real_report:
        return real_report

    if ulpin:
        where_sql = "lp.ulpin = :u"
        params: dict[str, Any] = {"u": ulpin.strip()}
    else:
        parts: list[str] = []
        params = {}
        if village and village.strip():
            parts.append("LOWER(lp.village) LIKE LOWER(:v)")
            params["v"] = f"%{village.strip()}%"
        if khasra and khasra.strip():
            parts.append("LOWER(COALESCE(lp.khasra_number, lp.survey_number)) LIKE LOWER(:k)")
            params["k"] = f"%{khasra.strip()}%"
        where_sql = " AND ".join(parts)

    parcel = (
        await db.execute(
            text(
                f"""
                SELECT
                    lp.parcel_id::text AS parcel_id, lp.ulpin, lp.village,
                    COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.land_use, lp.area_hectares, lp.cadastral_verified,
                    COALESCE(lp.verification_status, 'DEMO') AS verification_status,
                    COALESCE(lp.data_source, 'DEMO BOUNDARY') AS data_source,
                    COALESCE(lp.is_demo, TRUE) AS is_demo,
                    em.elevation_m, em.flood_risk_band,
                    em.source AS elevation_source
                FROM land_parcels lp
                LEFT JOIN parcel_elevation_metrics em ON em.parcel_id = lp.parcel_id
                WHERE {where_sql}
                ORDER BY lp.ulpin
                LIMIT 1
                """
            ),
            params,
        )
    ).mappings().first()

    if not parcel:
        raise HTTPException(status_code=404, detail="No matching Indore parcel found.")

    ndvi_obs = (
        await db.execute(
            text(
                """
                SELECT scene_id, image_date, cloud_cover_pct, ndvi_mean, ndvi_min, ndvi_max, pixel_count, is_demo
                FROM parcel_ndvi_observations
                WHERE LOWER(village) = LOWER(:v)
                ORDER BY image_date DESC
                LIMIT 1
                """
            ),
            {"v": parcel["village"]},
        )
    ).mappings().first()

    climate = (
        await db.execute(
            text(
                """
                SELECT observed_date, temp_max_c, temp_min_c, precipitation_mm, data_source, is_demo
                FROM indore_climate_observations
                ORDER BY observed_date DESC
                LIMIT 1
                """
            )
        )
    ).mappings().first()

    nearby_infra = (
        await db.execute(
            text(
                """
                SELECT layer_type, name, is_mock, distance_m
                FROM (
                    SELECT DISTINCT ON (sl.layer_type, LOWER(COALESCE(sl.name, '')))
                        sl.layer_type, sl.name, sl.is_mock,
                        ROUND(ST_Distance(lp.centroid::geography, sl.geometry::geography)::numeric, 0) AS distance_m
                    FROM land_parcels lp, spatial_layers sl
                    WHERE lp.parcel_id = CAST(:pid AS uuid)
                      AND sl.is_mock = FALSE
                      AND ST_DWithin(lp.centroid::geography, sl.geometry::geography, 1000)
                    ORDER BY sl.layer_type, LOWER(COALESCE(sl.name, '')), distance_m ASC
                ) dedup
                ORDER BY distance_m ASC
                LIMIT 6
                """
            ),
            {"pid": parcel["parcel_id"]},
        )
    ).mappings().all()

    nearby_pilots = (
        await db.execute(
            text(
                """
                SELECT ip.title, ip.program_type, ip.village, ip.status, ip.is_demo,
                       ROUND(ST_Distance(lp.centroid::geography, ip.pilot_geom::geography)::numeric, 0) AS distance_m
                FROM land_parcels lp, innovation_programs ip
                WHERE lp.parcel_id = CAST(:pid AS uuid)
                  AND ip.pilot_geom IS NOT NULL
                  AND ST_DWithin(lp.centroid::geography, ip.pilot_geom::geography, 5000)
                ORDER BY distance_m ASC
                LIMIT 5
                """
            ),
            {"pid": parcel["parcel_id"]},
        )
    ).mappings().all()

    area_ha = float(parcel["area_hectares"])
    area_sqm = round(area_ha * 10000.0, 1)
    ver_label = "verified" if parcel["cadastral_verified"] else "unverified / demo"
    ver_hi = "सत्यापित" if parcel["cadastral_verified"] else "असत्यापित / डेमो"
    badge = "DEMO" if parcel["is_demo"] else "REAL"
    flood_txt = parcel["flood_risk_band"] or "Not sampled yet"
    elev_txt = f"{parcel['elevation_m']:.1f} m" if parcel["elevation_m"] is not None else "Not sampled yet"

    summary_en = (
        f"This {badge} parcel in {parcel['village']}, Indore (Khasra {parcel['khasra_number']}) "
        f"covers {area_ha:.4f} ha ({area_sqm:,.0f} sq.m) with land use {parcel['land_use']} "
        f"and status '{ver_label}'. Terrain elevation is {elev_txt} (flood risk proxy: {flood_txt}). "
        f"Owner names and personal records are never shown publicly. "
        f"Court case details are hidden for your role."
    )
    summary_hi = (
        f"इंदौर के ग्राम {parcel['village']} में स्थित यह {badge} भूखंड (खसरा {parcel['khasra_number']}) "
        f"का क्षेत्रफल {area_ha:.4f} हेक्टेयर ({area_sqm:,.0f} वर्ग मीटर) है। भूमि उपयोग: {parcel['land_use']}, "
        f"स्थिति: {ver_hi}। ऊँचाई: {elev_txt} (बाढ़ जोखिम संकेत: {flood_txt})। "
        f"मालिक के नाम और व्यक्तिगत विवरण सार्वजनिक रूप से नहीं दिखाए जाते। "
        f"न्यायालयीन प्रकरण आपकी भूमिका के लिए छिपाए गए हैं।"
    )

    return {
        "notice": PUBLIC_NOTICE,
        "parcel": {
            "ulpin": "" if str(parcel["ulpin"]).startswith("UNKN-") else parcel["ulpin"],
            "village": parcel["village"],
            "khasra_number": parcel["khasra_number"],
            "district": "Indore",
            "land_use": parcel["land_use"],
            "area_hectares": area_ha,
            "area_sqm": area_sqm,
            "cadastral_verified": bool(parcel["cadastral_verified"]),
            "verification_status": parcel["verification_status"],
            "data_source": parcel["data_source"],
            "badge": badge,
        },
        "disputes": {"cases_masked": True, "mask_reason": "hidden for your role"},
        "elevation_and_climate": {
            "elevation_m": float(parcel["elevation_m"]) if parcel["elevation_m"] is not None else None,
            "flood_risk_band": parcel["flood_risk_band"],
            "elevation_source": parcel["elevation_source"],
            "latest_climate": {
                "observed_date": climate["observed_date"].isoformat(),
                "temp_max_c": float(climate["temp_max_c"]) if climate["temp_max_c"] is not None else None,
                "temp_min_c": float(climate["temp_min_c"]) if climate["temp_min_c"] is not None else None,
                "precipitation_mm": float(climate["precipitation_mm"]) if climate["precipitation_mm"] is not None else None,
                "source": climate["data_source"],
                "badge": "DEMO" if climate["is_demo"] else "REAL",
            }
            if climate
            else None,
        },
        "ndvi_latest": {
            "scene_id": ndvi_obs["scene_id"],
            "image_date": ndvi_obs["image_date"].isoformat(),
            "cloud_cover_pct": ndvi_obs["cloud_cover_pct"],
            "ndvi_mean": ndvi_obs["ndvi_mean"],
            "ndvi_min": ndvi_obs["ndvi_min"],
            "ndvi_max": ndvi_obs["ndvi_max"],
            "pixel_count": ndvi_obs["pixel_count"],
            "badge": "DEMO" if ndvi_obs["is_demo"] else "REAL",
        }
        if ndvi_obs
        else None,
        "nearby_infrastructure": [
            {
                "layer_type": r["layer_type"],
                "name": r["name"],
                "distance_m": int(r["distance_m"] or 0),
                "badge": "DEMO" if r["is_mock"] else "REAL",
            }
            for r in nearby_infra
        ],
        "nearby_projects": [
            {
                "title": r["title"],
                "program_type": r["program_type"],
                "village": r["village"],
                "status": r["status"],
                "distance_m": int(r["distance_m"] or 0),
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in nearby_pilots
        ],
        "plain_language": {"en": summary_en, "hi": summary_hi},
        "official_links": {
            "mp_bhulekh": "https://webgis2.mpbhulekh.gov.in/",
            "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
            "igrmp": "https://www.mpigr.gov.in/",
        },
    }


@router.get("/affected-check")
async def is_my_land_affected(
    request: Request,
    village: str = Query(..., min_length=1),
    khasra: str = Query(..., min_length=1),
    radius_m: int = Query(default=500, ge=50, le=5000),
    db: AsyncSession = Depends(get_db),
):
    """Spatial check: reports nearby real OSM corridors & demo projects without claiming official acquisition notice."""
    _enforce_public_rate_limit(request, "affected_check", max_per_min=20)
    parcel = (
        await db.execute(
            text(
                """
                SELECT parcel_id::text AS parcel_id, ulpin, village,
                       COALESCE(khasra_number, survey_number) AS khasra_number, is_demo
                FROM land_parcels
                WHERE LOWER(village) LIKE LOWER(:v)
                  AND LOWER(COALESCE(khasra_number, survey_number)) LIKE LOWER(:k)
                LIMIT 1
                """
            ),
            {"v": f"%{village.strip()}%", "k": f"%{khasra.strip()}%"},
        )
    ).mappings().first()

    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found for that village and khasra.")

    roads = (
        await db.execute(
            text(
                """
                SELECT layer_type, name, is_mock, distance_m
                FROM (
                    SELECT DISTINCT ON (sl.layer_type, LOWER(COALESCE(sl.name, '')))
                        sl.layer_type, sl.name, sl.is_mock,
                        ROUND(ST_Distance(lp.centroid::geography, sl.geometry::geography)::numeric, 0) AS distance_m
                    FROM land_parcels lp, spatial_layers sl
                    WHERE lp.parcel_id = CAST(:pid AS uuid)
                      AND sl.layer_type IN ('ROAD', 'CANAL')
                      AND ST_DWithin(lp.centroid::geography, sl.geometry::geography, :rad)
                    ORDER BY sl.layer_type, LOWER(COALESCE(sl.name, '')), distance_m ASC
                ) dedup
                ORDER BY distance_m ASC
                LIMIT 10
                """
            ),
            {"pid": parcel["parcel_id"], "rad": radius_m},
        )
    ).mappings().all()

    pilots = (
        await db.execute(
            text(
                """
                SELECT ip.title, ip.status, ip.is_demo,
                       ROUND(ST_Distance(lp.centroid::geography, ip.pilot_geom::geography)::numeric, 0) AS distance_m
                FROM land_parcels lp, innovation_programs ip
                WHERE lp.parcel_id = CAST(:pid AS uuid)
                  AND ip.pilot_geom IS NOT NULL
                  AND ST_DWithin(lp.centroid::geography, ip.pilot_geom::geography, :rad)
                ORDER BY distance_m ASC
                LIMIT 5
                """
            ),
            {"pid": parcel["parcel_id"], "rad": radius_m},
        )
    ).mappings().all()

    return {
        "notice": "Advisory proximity check only — NOT an official land acquisition notification.",
        "parcel": {
            "ulpin": parcel["ulpin"],
            "village": parcel["village"],
            "khasra_number": parcel["khasra_number"],
            "badge": "DEMO" if parcel["is_demo"] else "REAL",
        },
        "radius_m": radius_m,
        "affected_flag": bool(roads or pilots),
        "nearby_corridors": [
            {"layer_type": r["layer_type"], "name": r["name"], "distance_m": int(r["distance_m"] or 0), "badge": "DEMO" if r["is_mock"] else "REAL"}
            for r in roads
        ],
        "nearby_projects": [
            {"title": p["title"], "status": p["status"], "distance_m": int(p["distance_m"] or 0), "badge": "DEMO" if p["is_demo"] else "REAL"}
            for p in pilots
        ],
    }


@router.get("/rates")
async def list_guideline_rates(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            text(
                """
                SELECT rate_id::text AS rate_id, village, land_use, rate_per_sqm_inr,
                       stamp_duty_pct, registration_fee_pct, effective_date, source, is_demo
                FROM guideline_rates
                ORDER BY is_demo ASC, effective_date DESC, village ASC, land_use ASC
                """
            )
        )
    ).mappings().all()

    return {
        "notice": PUBLIC_NOTICE,
        "rates": [
            {
                **dict(r),
                "rate_per_sqm_inr": float(r["rate_per_sqm_inr"]),
                "stamp_duty_pct": float(r["stamp_duty_pct"]),
                "registration_fee_pct": float(r["registration_fee_pct"]),
                "effective_date": r["effective_date"].isoformat(),
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in rows
        ],
    }


@router.post("/rates", status_code=201)
async def upload_guideline_rate(
    payload: GuidelineRateCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in RATE_UPLOAD_ROLES and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only officials, policymakers, institutes, or admins can upload guideline rates.",
        )

    row = (
        await db.execute(
            text(
                """
                INSERT INTO guideline_rates
                    (village, land_use, rate_per_sqm_inr, stamp_duty_pct, registration_fee_pct, effective_date, source, is_demo, uploaded_by)
                VALUES
                    (:v, UPPER(:lu), :rate, :sd, :rf, :ed, :src, :demo, CAST(:uid AS uuid))
                RETURNING rate_id::text AS rate_id, village, land_use, effective_date, source, is_demo
                """
            ),
            {
                "v": payload.village.strip(),
                "lu": payload.land_use.strip(),
                "rate": payload.rate_per_sqm_inr,
                "sd": payload.stamp_duty_pct,
                "rf": payload.registration_fee_pct,
                "ed": payload.effective_date,
                "src": payload.source.strip(),
                "demo": payload.is_demo,
                "uid": str(current_user.user_id),
            },
        )
    ).mappings().first()

    await log_audit(
        db,
        action="GUIDELINE_RATE_UPLOAD",
        user_id=current_user.user_id,
        entity="guideline_rates",
        entity_id=row["rate_id"],
        details={"village": payload.village, "land_use": payload.land_use, "source": payload.source},
    )
    await db.commit()
    return {**dict(row), "effective_date": row["effective_date"].isoformat()}


@router.post("/calculator")
async def calculate_guideline_value(
    payload: CalculatorRequest,
    db: AsyncSession = Depends(get_db),
):
    """Strictly uses uploaded guideline_rates — prefers official (is_demo=FALSE) over indicative demo, never invents missing villages."""
    row = (
        await db.execute(
            text(
                """
                SELECT village, land_use, rate_per_sqm_inr, stamp_duty_pct,
                       registration_fee_pct, effective_date, source, is_demo
                FROM guideline_rates
                WHERE LOWER(village) LIKE LOWER(:v)
                  AND UPPER(land_use) = UPPER(:lu)
                ORDER BY is_demo ASC, effective_date DESC
                LIMIT 1
                """
            ),
            {"v": f"%{payload.village.strip()}%", "lu": payload.land_use.strip()},
        )
    ).mappings().first()

    if not row:
        return {
            "available": False,
            "message": f"No official published guideline rate has been uploaded yet for village '{payload.village}' ({payload.land_use}). Rates are never invented.",
            "notice": PUBLIC_NOTICE,
        }

    rate = float(row["rate_per_sqm_inr"])
    sd_pct = float(row["stamp_duty_pct"])
    rf_pct = float(row["registration_fee_pct"])
    guideline_value = round(payload.area_sqm * rate, 2)
    stamp_duty = round(guideline_value * (sd_pct / 100.0), 2)
    registration_fee = round(guideline_value * (rf_pct / 100.0), 2)
    return {
        "available": True,
        "notice": PUBLIC_NOTICE,
        "badge": "DEMO" if row["is_demo"] else "REAL",
        "source": row["source"],
        "effective_date": row["effective_date"].isoformat(),
        "village": row["village"],
        "land_use": row["land_use"],
        "area_sqm": payload.area_sqm,
        "rate_per_sqm_inr": rate,
        "guideline_value_inr": guideline_value,
        "stamp_duty_pct": sd_pct,
        "stamp_duty_inr": stamp_duty,
        "registration_fee_pct": rf_pct,
        "registration_fee_inr": registration_fee,
        "total_estimated_inr": round(guideline_value + stamp_duty + registration_fee, 2),
        "formula": "value = area_sqm × rate_per_sqm; stamp_duty = value × stamp_duty_pct/100; registration = value × registration_fee_pct/100",
    }


@router.post("/grievances", status_code=201)
async def submit_public_grievance(
    payload: GrievanceCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    _enforce_public_rate_limit(request, "grievance", max_per_min=5)
    _check_honeypot(payload.website)

    tracking = f"IND-{datetime.now(timezone.utc).year}-{secrets.token_hex(3).upper()}"
    row = (
        await db.execute(
            text(
                """
                INSERT INTO public_grievances
                    (tracking_number, request_type, village, khasra_number, ulpin, message, contact_hash)
                VALUES
                    (:tn, :rt, :v, :kn, :u, :msg, :ch)
                RETURNING tracking_number, request_type, village, status, created_at
                """
            ),
            {
                "tn": tracking,
                "rt": payload.request_type,
                "v": payload.village.strip(),
                "kn": payload.khasra_number.strip() if payload.khasra_number else None,
                "u": payload.ulpin.strip() if payload.ulpin else None,
                "msg": payload.message.strip(),
                "ch": _hash_contact(payload.contact),
            },
        )
    ).mappings().first()
    await db.commit()
    return {
        "tracking_number": row["tracking_number"],
        "request_type": row["request_type"],
        "village": row["village"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat(),
        "notice": "Save this tracking number to check status. No personal contact details are shown publicly.",
    }


@router.get("/grievances/{tracking_number}")
async def track_public_grievance(
    tracking_number: str,
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            text(
                """
                SELECT tracking_number, request_type, village, khasra_number,
                       status, resolution_note, created_at, updated_at
                FROM public_grievances
                WHERE UPPER(tracking_number) = UPPER(:tn)
                """
            ),
            {"tn": tracking_number.strip()},
        )
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Tracking number not found.")
    return {
        "tracking_number": row["tracking_number"],
        "request_type": row["request_type"],
        "village": row["village"],
        "khasra_number": row["khasra_number"],
        "status": row["status"],
        "resolution_note": row["resolution_note"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


@router.post("/watches", status_code=201)
async def create_watch(
    payload: WatchCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    _enforce_public_rate_limit(request, "watch", max_per_min=8)
    _check_honeypot(payload.website)

    contact_hash = _hash_contact(payload.contact)
    await db.execute(
        text(
            """
            INSERT INTO parcel_watches (contact_hash, target_type, target_id)
            VALUES (:ch, :tt, :tid)
            ON CONFLICT (contact_hash, target_type, target_id) DO UPDATE SET is_active = TRUE
            """
        ),
        {"ch": contact_hash, "tt": payload.target_type, "tid": payload.target_id.strip()},
    )
    await db.commit()
    return {
        "subscribed": True,
        "target_type": payload.target_type,
        "target_id": payload.target_id.strip(),
        "notice": "Alert watch saved (contact hashed for privacy). Email delivery requires SMTP configuration.",
    }


@router.get("/library")
async def public_research_library(db: AsyncSession = Depends(get_db)):
    docs = (
        await db.execute(
            text(
                """
                SELECT doc_id::text AS doc_id, title, doc_type, source_url,
                       publication_date, COALESCE(data_source, 'DEMO') AS data_source,
                       COALESCE(is_demo, TRUE) AS is_demo
                FROM documents
                WHERE is_public = TRUE
                ORDER BY created_at DESC
                LIMIT 50
                """
            )
        )
    ).mappings().all()

    papers = (
        await db.execute(
            text(
                """
                SELECT paper_id, title, publication_year, authors, doi, landing_url,
                       data_source, is_demo
                FROM indore_research_papers
                ORDER BY publication_year DESC NULLS LAST
                LIMIT 50
                """
            )
        )
    ).mappings().all()

    return {
        "notice": PUBLIC_NOTICE,
        "documents": [
            {
                **dict(d),
                "publication_date": d["publication_date"].isoformat() if d["publication_date"] else None,
                "badge": "DEMO" if d["is_demo"] else "REAL",
            }
            for d in docs
        ],
        "openalex_papers": [
            {**dict(p), "badge": "DEMO" if p["is_demo"] else "REAL"}
            for p in papers
        ],
    }


@router.get("/library/{doc_id}")
async def get_public_library_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Return full readable text (from document_chunks) for a single public library document."""
    doc = (
        await db.execute(
            text(
                """
                SELECT doc_id::text AS doc_id, title, doc_type, source_url,
                       publication_date, COALESCE(data_source, 'DEMO') AS data_source,
                       COALESCE(is_demo, TRUE) AS is_demo,
                       summary_en, summary_hi
                FROM documents
                WHERE doc_id::text = :did AND is_public = TRUE
                """
            ),
            {"did": doc_id},
        )
    ).mappings().first()
    if not doc:
        raise HTTPException(status_code=404, detail="Public library document not found.")

    chunks = (
        await db.execute(
            text(
                """
                SELECT chunk_index, section_ref, content
                FROM document_chunks
                WHERE doc_id::text = :did
                ORDER BY chunk_index ASC
                LIMIT 100
                """
            ),
            {"did": doc_id},
        )
    ).mappings().all()

    return {
        "notice": PUBLIC_NOTICE,
        "document": {
            **dict(doc),
            "publication_date": doc["publication_date"].isoformat() if doc["publication_date"] else None,
            "badge": "DEMO" if doc["is_demo"] else "REAL",
        },
        "sections": [
            {
                "chunk_index": int(c["chunk_index"]),
                "section_ref": c["section_ref"] or f"Section {int(c['chunk_index']) + 1}",
                "content": c["content"],
            }
            for c in chunks
        ],
    }


@router.get("/datasets")
async def public_open_datasets(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            text(
                """
                SELECT dataset_id::text AS dataset_id, name, source, format, sha256,
                       COALESCE(is_demo, TRUE) AS is_demo, created_at
                FROM datasets
                ORDER BY COALESCE(is_demo, TRUE) ASC, created_at DESC
                LIMIT 50
                """
            )
        )
    ).mappings().all()

    return {
        "notice": PUBLIC_NOTICE,
        "datasets": [
            {
                **dict(r),
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in rows
        ],
    }


@router.get("/projects")
async def public_project_tracker(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            text(
                """
                SELECT proposal_id, proposal_number, project_name, sector,
                       sub_district, district, status, land_area_ha,
                       application_date, grant_date, proposal_url, snapshot_date,
                       attribution, licence
                FROM env_projects
                WHERE LOWER(district) LIKE '%indore%'
                ORDER BY application_date DESC NULLS LAST
                LIMIT 100
                """
            )
        )
    ).mappings().all()

    total_indore = int(
        (await db.execute(text("SELECT COUNT(*) FROM env_projects WHERE LOWER(district) LIKE '%indore%'"))).scalar() or 0
    )
    snap = (await db.execute(text("SELECT MAX(snapshot_date) FROM env_projects"))).scalar()

    return {
        "notice": "Real PARIVESH Madhya Pradesh environmental approvals (ODbL 1.0). Environmental approval does NOT mean construction is ongoing or finished.",
        "attribution": "PARIVESH (MoEFCC) via planemad/india-environmental-approvals",
        "licence": "ODbL 1.0",
        "snapshot_date": snap.isoformat() if snap else None,
        "total_indore": total_indore,
        "projects": [
            {
                "program_id": r["proposal_id"],
                "proposal_number": r["proposal_number"],
                "title": r["project_name"] or r["proposal_number"] or r["proposal_id"],
                "program_type": r["sector"] or "Environmental Clearance",
                "village": r["sub_district"] or r["district"] or "Indore",
                "status": r["status"],
                "land_area_ha": float(r["land_area_ha"]) if r["land_area_ha"] is not None else None,
                "application_date": r["application_date"].isoformat() if r["application_date"] else None,
                "proposal_url": r["proposal_url"],
                "badge": "REAL",
            }
            for r in rows
        ],
    }
