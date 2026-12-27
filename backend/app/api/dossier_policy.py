"""Phase 4: Unified Parcel Dossier, Policy Simulation Sandbox, Corridor What-If & Evidence Trail."""

import json
import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(tags=["dossier-policy"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}
SIM_ALLOWED_ROLES = {"RESEARCHER", "POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE"}

BASE_CIRCLE_RATE_INR_PER_HA = 4_500_000.0  # INR 45 Lakh/ha indicative Indore peri-urban baseline


class PolicySimulationRequest(BaseModel):
    village: str | None = Field(default=None, max_length=100)
    circle_rate_multiplier: float = Field(default=1.2, ge=0.5, le=5.0)
    buffer_width_m: float = Field(default=100.0, ge=10.0, le=2000.0)
    compensation_multiplier: float = Field(default=2.0, ge=1.0, le=4.0)
    target_zoning: str = Field(default="MIXED_USE", max_length=64)
    proposed_road_geojson: dict[str, Any] | None = None


class CorridorRouteInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    coordinates: list[list[float]] = Field(..., min_length=2)


class CorridorCompareRequest(BaseModel):
    buffer_width_m: float = Field(default=60.0, ge=10.0, le=1000.0)
    compensation_multiplier: float = Field(default=2.0, ge=1.0, le=4.0)
    routes: list[CorridorRouteInput] = Field(..., min_length=2, max_length=3)


@router.get("/parcels/{ulpin}/dossier")
async def get_parcel_dossier(
    ulpin: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    parcel = (
        await db.execute(
            text(
                """
                SELECT
                    parcel_id::text AS parcel_id, ulpin, state_code, district, village,
                    COALESCE(khasra_number, survey_number) AS khasra_number,
                    land_use, area_hectares, owner_count, cadastral_verified,
                    COALESCE(verification_status, 'DEMO_BOUNDARY') AS verification_status,
                    COALESCE(data_source, 'DEMO BOUNDARY') AS data_source,
                    COALESCE(is_demo, TRUE) AS is_demo,
                    ndvi_degradation, dist_infra_km, circle_rate_var_pct, canal_irrigation
                FROM land_parcels
                WHERE ulpin = :u
                """
            ),
            {"u": ulpin},
        )
    ).mappings().first()

    if not parcel:
        raise HTTPException(status_code=404, detail=f"Parcel {ulpin} not found.")

    masked = current_user.role in MASKED_ROLES

    # Court cases (strict role masking)
    if masked:
        dispute_section: dict[str, Any] = {
            "cases_masked": True,
            "mask_reason": "hidden for your role",
            "pending_count": None,
            "cases": [],
        }
    else:
        cases = (
            await db.execute(
                text(
                    """
                    SELECT case_number, status, filing_date, court_name
                    FROM court_cases
                    WHERE parcel_id::text = :pid
                    ORDER BY filing_date DESC NULLS LAST
                    """
                ),
                {"pid": parcel["parcel_id"]},
            )
        ).mappings().all()
        dispute_section = {
            "cases_masked": False,
            "mask_reason": None,
            "pending_count": sum(1 for c in cases if c["status"] == "PENDING"),
            "cases": [
                {
                    "case_number": c["case_number"],
                    "status": c["status"],
                    "filing_date": c["filing_date"].isoformat() if c["filing_date"] else None,
                    "court_name": c["court_name"],
                }
                for c in cases
            ],
        }

    # NDVI History
    ndvi_rows = (
        await db.execute(
            text(
                """
                SELECT year, ndvi_mean, land_use AS land_use_snapshot
                FROM parcel_ndvi_history
                WHERE parcel_id::text = :pid
                ORDER BY year
                """
            ),
            {"pid": parcel["parcel_id"]},
        )
    ).mappings().all()

    # Recent Indore climate observations
    climate_rows = (
        await db.execute(
            text(
                """
                SELECT observed_date, temp_max_c, temp_min_c, precipitation_mm, data_source, is_demo
                FROM indore_climate_observations
                ORDER BY observed_date DESC
                LIMIT 7
                """
            )
        )
    ).mappings().all()

    # Related statutory / policy docs
    is_public = current_user.role == "PUBLIC"
    pub_sql = "WHERE is_public = TRUE" if is_public else ""
    docs = (
        await db.execute(
            text(
                f"""
                SELECT doc_id::text AS doc_id, title, doc_type
                FROM documents
                {pub_sql}
                ORDER BY created_at DESC
                LIMIT 5
                """
            )
        )
    ).mappings().all()

    return {
        "parcel": {
            **dict(parcel),
            "area_hectares": float(parcel["area_hectares"]),
            "badge": "DEMO" if parcel["is_demo"] else "REAL",
        },
        "disputes": dispute_section,
        "ndvi_history": [
            {
                "year": int(r["year"]),
                "ndvi_mean": float(r["ndvi_mean"]),
                "land_use_snapshot": r["land_use_snapshot"],
            }
            for r in ndvi_rows
        ],
        "climate_recent": [
            {
                "observed_date": r["observed_date"].isoformat(),
                "temp_max_c": float(r["temp_max_c"]) if r["temp_max_c"] is not None else None,
                "temp_min_c": float(r["temp_min_c"]) if r["temp_min_c"] is not None else None,
                "precipitation_mm": float(r["precipitation_mm"]) if r["precipitation_mm"] is not None else None,
                "source": r["data_source"],
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in climate_rows
        ],
        "related_laws": [dict(d) for d in docs],
        "official_links": {
            "mp_bhulekh": "https://mpbhulekh.gov.in/",
            "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
        },
        "evidence_trail": {
            "data_sources": [parcel["data_source"], "Open-Meteo ERA5 (if synced)", "Repository Legal Corpus"],
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Decision-support dossier only; verify against official MP Bhulekh and eCourts records.",
        },
    }


@router.post("/simulations/policy")
async def run_policy_simulation(
    payload: PolicySimulationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in SIM_ALLOWED_ROLES or current_user.is_admin:
        raise HTTPException(status_code=403, detail="Your role is not permitted to run policy simulations.")

    if payload.proposed_road_geojson:
        geom_json = json.dumps(payload.proposed_road_geojson)
        rows = (
            await db.execute(
                text(
                    """
                    SELECT
                        lp.parcel_id::text AS parcel_id, lp.ulpin, lp.village,
                        lp.land_use, lp.area_hectares, lp.owner_count,
                        COALESCE(lp.is_demo, TRUE) AS is_demo,
                        (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                    FROM land_parcels lp
                    WHERE ST_DWithin(
                        lp.geometry::geography,
                        ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)::geography,
                        :buf
                    )
                    """
                ),
                {"g": geom_json, "buf": payload.buffer_width_m},
            )
        ).mappings().all()
    else:
        where_sql = "WHERE LOWER(lp.village) LIKE LOWER(:v)" if payload.village else ""
        params = {"v": f"%{payload.village.strip()}%"} if payload.village else {}
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT
                        lp.parcel_id::text AS parcel_id, lp.ulpin, lp.village,
                        lp.land_use, lp.area_hectares, lp.owner_count,
                        COALESCE(lp.is_demo, TRUE) AS is_demo,
                        (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                    FROM land_parcels lp
                    {where_sql}
                    LIMIT 500
                    """
                ),
                params,
            )
        ).mappings().all()

    affected_count = len(rows)
    total_area_ha = round(sum(float(r["area_hectares"]) for r in rows), 4)
    farmland_ha = round(sum(float(r["area_hectares"]) for r in rows if r["land_use"] == "AGRICULTURAL"), 4)
    est_households = int(round(sum(int(r["owner_count"]) * 1.15 for r in rows)))
    total_disputes = sum(int(r["pending_cases"] or 0) for r in rows)

    # RFCTLARR-style transparent cost formula
    # Cost = Total_Area_Ha * Base_Circle_Rate * Circle_Rate_Multiplier * Compensation_Multiplier * (1 + Solatium_100%)
    solatium_factor = 2.0
    base_cost_inr = (
        total_area_ha
        * BASE_CIRCLE_RATE_INR_PER_HA
        * payload.circle_rate_multiplier
        * payload.compensation_multiplier
        * solatium_factor
    )
    uncertainty_low_inr = round(base_cost_inr * 0.85, 2)
    uncertainty_high_inr = round(base_cost_inr * 1.15, 2)

    masked = current_user.role in MASKED_ROLES
    any_demo = any(bool(r["is_demo"]) for r in rows)

    return {
        "district": "Indore",
        "badge": "DEMO" if any_demo else "REAL",
        "parameters": payload.model_dump(),
        "impact": {
            "affected_parcels": affected_count,
            "total_area_hectares": total_area_ha,
            "farmland_loss_hectares": farmland_ha,
            "estimated_households": est_households,
            "pending_disputes": None if masked else total_disputes,
            "disputes_masked": masked,
            "mask_reason": "hidden for your role" if masked else None,
            "estimated_cost_inr": round(base_cost_inr, 2),
            "estimated_cost_crore": round(base_cost_inr / 1e7, 3),
            "uncertainty_band_inr": {"low": uncertainty_low_inr, "high": uncertainty_high_inr},
            "uncertainty_band_crore": {
                "low": round(uncertainty_low_inr / 1e7, 3),
                "high": round(uncertainty_high_inr / 1e7, 3),
            },
        },
        "formulas": {
            "compensation_cost": "Area_ha * Base_Circle_Rate (45 Lakh INR/ha) * Circle_Rate_Multiplier * Compensation_Multiplier * 2.0 (100% Solatium under RFCTLARR 2013)",
            "household_estimate": "sum(owner_count * 1.15)",
            "uncertainty_band": "+/- 15% around point estimate to reflect market-vs-circle-rate variance",
        },
        "assumptions": [
            "Indicative Indore peri-urban circle rate baseline of INR 45,00,000 per hectare.",
            "100% solatium factor applied per RFCTLARR Act, 2013 First Schedule.",
            "Household count is an estimate derived from recorded co-owner count (1.15 multiplier).",
            "Decision-support estimate only; not a legal land acquisition award.",
        ],
        "evidence_trail": {
            "parcel_source": "DEMO BOUNDARY" if any_demo else "Registered Cadastral Parcels",
            "statutory_reference": "RFCTLARR Act, 2013 (First Schedule)",
            "computed_at": datetime.now(timezone.utc).isoformat(),
        },
    }


@router.post("/corridors/compare")
async def compare_corridors(
    payload: CorridorCompareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in SIM_ALLOWED_ROLES or current_user.is_admin:
        raise HTTPException(status_code=403, detail="Your role is not permitted to run corridor comparisons.")

    masked = current_user.role in MASKED_ROLES
    results = []

    for route in payload.routes:
        line_geojson = json.dumps({"type": "LineString", "coordinates": route.coordinates})
        rows = (
            await db.execute(
                text(
                    """
                    SELECT
                        lp.land_use, lp.area_hectares, lp.owner_count,
                        (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                    FROM land_parcels lp
                    WHERE ST_DWithin(
                        lp.geometry::geography,
                        ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)::geography,
                        :buf
                    )
                    """
                ),
                {"g": line_geojson, "buf": payload.buffer_width_m},
            )
        ).mappings().all()

        area_ha = round(sum(float(r["area_hectares"]) for r in rows), 4)
        farmland_ha = round(sum(float(r["area_hectares"]) for r in rows if r["land_use"] == "AGRICULTURAL"), 4)
        disputes = sum(int(r["pending_cases"] or 0) for r in rows)
        cost_cr = round((area_ha * BASE_CIRCLE_RATE_INR_PER_HA * payload.compensation_multiplier * 2.0) / 1e7, 3)

        results.append(
            {
                "name": route.name,
                "affected_parcels": len(rows),
                "total_area_hectares": area_ha,
                "farmland_loss_hectares": farmland_ha,
                "pending_disputes": None if masked else disputes,
                "disputes_masked": masked,
                "mask_reason": "hidden for your role" if masked else None,
                "estimated_cost_crore": cost_cr,
            }
        )

    best = min(results, key=lambda x: (x["estimated_cost_crore"], x["farmland_loss_hectares"]))
    return {
        "buffer_width_m": payload.buffer_width_m,
        "compensation_multiplier": payload.compensation_multiplier,
        "routes": results,
        "recommended_lowest_impact": best["name"],
        "disclaimer": "Corridor comparison is an advisory decision-support estimate.",
    }
