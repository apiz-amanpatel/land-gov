"""Phase 4: Unified Parcel Dossier, Policy Simulation Sandbox, Corridor What-If & Evidence Trail."""

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services.cadastral import get_cadastral_field_report, has_cadastral_fields, has_table

router = APIRouter(tags=["dossier-policy"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}
SIM_ALLOWED_ROLES = {"RESEARCHER", "POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE"}

BASE_CIRCLE_RATE_INR_PER_HA = 4_500_000.0  # INR 45 Lakh/ha indicative Indore peri-urban baseline

# Area-specific indicative Indore circle rate baselines (INR/ha) so every tehsil/suburb works accurately
INDORE_AREA_BASELINES: dict[str, tuple[str, float]] = {
    "rau": ("Rau (Indore)", 4_500_000.0),
    "bijalpur": ("Bijalpur (Indore)", 5_500_000.0),
    "bijalpura": ("Bijalpur (Indore)", 5_500_000.0),
    "hukmakhedi": ("Hukmakhedi (Indore)", 4_200_000.0),
    "rangwasa": ("Rangwasa (Indore)", 4_000_000.0),
    "mhow": ("Dr. Ambedkar Nagar / Mhow (Indore)", 3_800_000.0),
    "sanwer": ("Sanwer Tehsil (Indore)", 3_400_000.0),
    "sawer": ("Sanwer Tehsil (Indore)", 3_400_000.0),
    "depalpur": ("Depalpur Tehsil (Indore)", 2_900_000.0),
    "hatod": ("Hatod Tehsil (Indore)", 3_200_000.0),
    "vijay nagar": ("Vijay Nagar (Indore Urban)", 9_500_000.0),
    "super corridor": ("Super Corridor (Indore)", 7_200_000.0),
    "nipania": ("Nipania (Indore)", 7_800_000.0),
    "bicholi": ("Bicholi Mardana (Indore)", 6_800_000.0),
    "kanadia": ("Kanadia (Indore)", 6_200_000.0),
    "palasia": ("Palasia (Indore Urban)", 11_000_000.0),
    "indore": ("Indore District (All Areas)", 5_200_000.0),
}

# Transparent zoning policy profiles so Target Zoning genuinely changes impact, cost & assumptions
ZONING_PROFILES: dict[str, dict[str, Any]] = {
    "GREEN_BELT": {
        "label": "Green Belt / Agricultural Protection",
        "cost_factor": 0.65,
        "farmland_conversion_ratio": 0.0,
        "displacement_factor": 0.35,
        "rule_note": "Green Belt preserves agricultural parcels (0% farmland conversion; conservation easement rate 0.65x; minimal household displacement 0.35x).",
    },
    "MIXED_USE": {
        "label": "Mixed-Use Peri-Urban Zone",
        "cost_factor": 1.00,
        "farmland_conversion_ratio": 0.80,
        "displacement_factor": 1.00,
        "rule_note": "Mixed-Use applies 1.00x baseline acquisition valuation with 80% agricultural land conversion and standard 1.00x household impact.",
    },
    "RESIDENTIAL": {
        "label": "Residential Township Zone",
        "cost_factor": 1.15,
        "farmland_conversion_ratio": 0.90,
        "displacement_factor": 1.10,
        "rule_note": "Residential rezoning applies 1.15x urban valuation uplift with 90% farmland conversion and 1.10x residential relocation demand.",
    },
    "COMMERCIAL": {
        "label": "Commercial Corridor Zone",
        "cost_factor": 1.40,
        "farmland_conversion_ratio": 1.00,
        "displacement_factor": 1.15,
        "rule_note": "Commercial zoning applies 1.40x commercial circle-rate premium with 100% farmland conversion and 1.15x livelihood/relocation impact.",
    },
    "INDUSTRIAL": {
        "label": "Industrial / Logistics Park",
        "cost_factor": 1.25,
        "farmland_conversion_ratio": 1.00,
        "displacement_factor": 1.20,
        "rule_note": "Industrial zoning applies 1.25x industrial acquisition factor with 100% farmland conversion and 1.20x R&R livelihood impact.",
    },
    "INFRASTRUCTURE": {
        "label": "Public Infrastructure Corridor",
        "cost_factor": 1.10,
        "farmland_conversion_ratio": 0.95,
        "displacement_factor": 1.05,
        "rule_note": "Public Infrastructure applies 1.10x corridor acquisition factor with 95% farmland conversion under RFCTLARR 2013.",
    },
}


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
    real_report = await get_cadastral_field_report(db, ulpin=ulpin, role=current_user.role)
    if real_report:
        return real_report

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


def _resolve_area_baseline(raw_village: str | None) -> tuple[str, float]:
    q = (raw_village or "").strip()
    if not q:
        return "Indore District (All Areas)", INDORE_AREA_BASELINES["indore"][1]
    low = q.lower()
    for key, (label, rate) in INDORE_AREA_BASELINES.items():
        if key in low or low in key:
            return label, rate
    return f"{q} (Indore District)", BASE_CIRCLE_RATE_INR_PER_HA


@router.post("/simulations/policy")
async def run_policy_simulation(
    payload: PolicySimulationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in SIM_ALLOWED_ROLES or current_user.is_admin:
        raise HTTPException(status_code=403, detail="Your role is not permitted to run policy simulations.")

    zoning_key = payload.target_zoning.strip().upper()
    zoning = ZONING_PROFILES.get(
        zoning_key,
        {
            "label": zoning_key.replace("_", " ").title(),
            "cost_factor": 1.00,
            "farmland_conversion_ratio": 0.85,
            "displacement_factor": 1.00,
            "rule_note": f"Custom zoning '{zoning_key}' uses 1.00x baseline acquisition factor.",
        },
    )

    area_label, area_base_rate = _resolve_area_baseline(payload.village)
    used_district_fallback = False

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
        buffer_coverage = 1.0
        scope_desc = f"Custom drawn corridor ({payload.buffer_width_m:.0f} m buffer)"
    else:
        raw_v = (payload.village or "").strip()
        is_district_wide = (not raw_v) or raw_v.lower() in {"indore", "indore district", "all", "all indore"}

        if is_district_wide:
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
                        WHERE LOWER(lp.district) LIKE '%indore%'
                        ORDER BY COALESCE(lp.dist_infra_km, 99.0) ASC, lp.ulpin ASC
                        LIMIT 500
                        """
                    )
                )
            ).mappings().all()
        else:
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
                        WHERE LOWER(lp.village) LIKE LOWER(:v)
                           OR LOWER(lp.district) LIKE LOWER(:v)
                        ORDER BY COALESCE(lp.dist_infra_km, 99.0) ASC, lp.ulpin ASC
                        LIMIT 500
                        """
                    ),
                    {"v": f"%{raw_v}%"},
                )
            ).mappings().all()

            # Fallback to Indore District parcel sample if exact cadastral polygons for this Indore sub-area aren't uploaded yet
            if not rows:
                used_district_fallback = True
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
                            WHERE LOWER(lp.district) LIKE '%indore%'
                            ORDER BY COALESCE(lp.dist_infra_km, 99.0) ASC, lp.ulpin ASC
                            LIMIT 500
                            """
                        )
                    )
                ).mappings().all()

        buffer_coverage = round(min(1.0, max(0.20, 0.35 + (payload.buffer_width_m / 600.0))), 3)
        affected_slice = max(1, int(round(len(rows) * buffer_coverage))) if rows else 0
        rows = rows[:affected_slice]
        if used_district_fallback:
            scope_desc = (
                f"{area_label} — modeled via Indore District baseline parcel sample "
                f"({payload.buffer_width_m:.0f} m corridor footprint = {int(buffer_coverage * 100)}% of sample; "
                f"upload digitized cadastral GeoJSON for exact local polygons)"
            )
        else:
            scope_desc = f"{area_label} ({payload.buffer_width_m:.0f} m corridor footprint = {int(buffer_coverage * 100)}% of nearest parcels)"

    affected_count = len(rows)
    total_area_ha = round(sum(float(r["area_hectares"]) for r in rows), 4)
    raw_farmland_ha = sum(float(r["area_hectares"]) for r in rows if r["land_use"] == "AGRICULTURAL")
    farmland_ha = round(raw_farmland_ha * float(zoning["farmland_conversion_ratio"]), 4)
    est_households = int(
        round(sum(int(r["owner_count"]) * 1.15 for r in rows) * float(zoning["displacement_factor"]))
    )
    total_disputes = sum(int(r["pending_cases"] or 0) for r in rows)

    solatium_factor = 2.0
    zoning_cost_factor = float(zoning["cost_factor"])
    base_cost_inr = (
        total_area_ha
        * area_base_rate
        * payload.circle_rate_multiplier
        * payload.compensation_multiplier
        * zoning_cost_factor
        * solatium_factor
    )
    uncertainty_low_inr = round(base_cost_inr * 0.85, 2)
    uncertainty_high_inr = round(base_cost_inr * 1.15, 2)

    masked = current_user.role in MASKED_ROLES
    any_demo = any(bool(r["is_demo"]) for r in rows) or used_district_fallback
    rate_lakh = area_base_rate / 100_000.0

    return {
        "district": "Indore",
        "area_resolved": area_label,
        "used_district_baseline_fallback": used_district_fallback,
        "badge": "DEMO" if any_demo else "REAL",
        "parameters": payload.model_dump(),
        "zoning_profile": {
            "code": zoning_key,
            "label": zoning["label"],
            "cost_factor": zoning_cost_factor,
            "farmland_conversion_ratio": zoning["farmland_conversion_ratio"],
            "displacement_factor": zoning["displacement_factor"],
        },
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
            "compensation_cost": (
                f"{total_area_ha:.4f} ha × ₹{rate_lakh:.1f}L/ha ({area_label}) × {payload.circle_rate_multiplier:.2f}x (circle) "
                f"× {payload.compensation_multiplier:.2f}x (RFCTLARR) × {zoning_cost_factor:.2f}x ({zoning_key}) "
                f"× 2.0 (100% solatium) = ₹{base_cost_inr / 1e7:.3f} Cr"
            ),
            "farmland_impact": (
                f"{raw_farmland_ha:.4f} ha agricultural × {int(float(zoning['farmland_conversion_ratio']) * 100)}% "
                f"({zoning['label']}) = {farmland_ha:.4f} ha converted"
            ),
            "household_estimate": (
                f"sum(owner_count × 1.15) × {float(zoning['displacement_factor']):.2f}x ({zoning_key}) = {est_households}"
            ),
            "uncertainty_band": f"+/- 15% around ₹{base_cost_inr / 1e7:.3f} Cr -> [₹{uncertainty_low_inr / 1e7:.3f} Cr, ₹{uncertainty_high_inr / 1e7:.3f} Cr]",
        },
        "assumptions": [
            f"Target scope: {scope_desc}.",
            f"Target zoning ({zoning['label']}): {zoning['rule_note']}",
            f"Circle rate multiplier {payload.circle_rate_multiplier:.2f}x applied to indicative {area_label} baseline (₹{area_base_rate:,.0f}/ha).",
            f"RFCTLARR Act 2013 compensation multiplier {payload.compensation_multiplier:.2f}x + 100% solatium factor (2.0x).",
            "Decision-support estimate only; not a legal land acquisition award.",
        ],
        "evidence_trail": {
            "parcel_source": (
                f"{'DEMO BOUNDARY (Indore Baseline Sample)' if used_district_fallback else 'DEMO BOUNDARY' if any_demo else 'Registered Cadastral Parcels'} — "
                f"{affected_count} parcels for {area_label} ({zoning_key}, {payload.buffer_width_m:.0f} m buffer)"
            ),
            "statutory_reference": f"RFCTLARR Act, 2013 (First Schedule, {payload.compensation_multiplier:.1f}x + 100% Solatium) & MP Town & Country Planning ({zoning_key})",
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
    use_real = await has_cadastral_fields(db)
    use_real_cases = use_real and await has_table(db, "field_court_cases")
    results = []

    for route in payload.routes:
        line_geojson = json.dumps({"type": "LineString", "coordinates": route.coordinates})
        if use_real:
            row = (
                await db.execute(
                    text(
                        """
                        WITH route_geom AS (
                            SELECT ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326) AS g
                        ),
                        buf AS (
                            SELECT ST_Buffer(g::geography, :buf)::geometry AS g
                            FROM route_geom
                        )
                        SELECT
                            COUNT(*) AS affected_parcels,
                            COALESCE(SUM(cf.area_ha), 0) AS total_area_ha,
                            COALESCE(SUM(CASE WHEN cf.pressure IS NOT NULL THEN cf.area_ha ELSE 0 END), 0) AS farmland_ha
                        FROM cadastral_fields cf
                        CROSS JOIN buf
                        WHERE ST_Intersects(cf.geometry, buf.g)
                        """
                    ),
                    {"g": line_geojson, "buf": payload.buffer_width_m},
                )
            ).mappings().one()
            disputes = 0
            if not masked and use_real_cases:
                disputes = int(
                    (
                        await db.execute(
                            text(
                                """
                                WITH route_geom AS (
                                    SELECT ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326) AS g
                                ),
                                buf AS (
                                    SELECT ST_Buffer(g::geography, :buf)::geometry AS g
                                    FROM route_geom
                                )
                                SELECT COUNT(DISTINCT cf.ulpin)
                                FROM cadastral_fields cf
                                JOIN field_court_cases fcc ON fcc.ulpin = cf.ulpin AND UPPER(fcc.status) = 'PENDING'
                                CROSS JOIN buf
                                WHERE ST_Intersects(cf.geometry, buf.g)
                                """
                            ),
                            {"g": line_geojson, "buf": payload.buffer_width_m},
                        )
                    ).scalar()
                    or 0
                )
            area_ha = round(float(row["total_area_ha"]), 4)
            farmland_ha = round(float(row["farmland_ha"]), 4)
            affected_count = int(row["affected_parcels"])
            cost_cr = round((area_ha * BASE_CIRCLE_RATE_INR_PER_HA * payload.compensation_multiplier * 2.0) / 1e7, 3)
            results.append(
                {
                    "name": route.name,
                    "data_source": "REAL",
                    "affected_parcels": affected_count,
                    "total_area_hectares": area_ha,
                    "farmland_loss_hectares": farmland_ha,
                    "pending_disputes": None if masked else disputes,
                    "disputes_masked": masked,
                    "mask_reason": "hidden for your role" if masked else None,
                    "estimated_cost_crore": cost_cr,
                }
            )
            continue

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
        "source_table": "cadastral_fields" if use_real else "land_parcels",
        "data_source": "REAL" if use_real else "DEMO",
        "buffer_width_m": payload.buffer_width_m,
        "compensation_multiplier": payload.compensation_multiplier,
        "routes": results,
        "recommended_lowest_impact": best["name"],
        "disclaimer": (
            "Corridor comparison computed on real Indore khasra boundaries (no owner PII). Advisory decision-support estimate."
            if use_real
            else "Corridor comparison computed on demo parcels (load real khasras with load_cadastral). Advisory decision-support estimate."
        ),
    }
