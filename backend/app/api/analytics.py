"""Phase 5: Advanced Analytics — Trends, Hotspots, Village Comparison & Explainable Scores (Indore District)."""

import math
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/analytics", tags=["analytics"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}


@router.get("/trends")
async def get_ndvi_and_landuse_trends(
    village: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    where_sql = "WHERE LOWER(lp.village) LIKE LOWER(:v)" if village else ""
    params = {"v": f"%{village.strip()}%"} if village else {}

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    h.year,
                    ROUND(AVG(h.ndvi_mean)::numeric, 4) AS mean_ndvi,
                    COUNT(*) AS observations,
                    SUM(CASE WHEN h.land_use = 'AGRICULTURAL' THEN 1 ELSE 0 END) AS agricultural_count
                FROM parcel_ndvi_history h
                JOIN land_parcels lp ON lp.parcel_id = h.parcel_id
                {where_sql}
                GROUP BY h.year
                ORDER BY h.year
                """
            ),
            params,
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "village_filter": village,
        "badge": "DEMO",
        "source": "parcel_ndvi_history (Indore Demo Baseline)",
        "series": [
            {
                "year": int(r["year"]),
                "mean_ndvi": float(r["mean_ndvi"]),
                "observations": int(r["observations"]),
                "agricultural_count": int(r["agricultural_count"]),
            }
            for r in rows
        ],
    }


@router.get("/hotspots")
async def detect_spatial_hotspots(
    metric: str = Query(default="ndvi_degradation", pattern="^(ndvi_degradation|litigation)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    masked = current_user.role in MASKED_ROLES
    if metric == "litigation" and masked:
        return {
            "district": "Indore",
            "metric": metric,
            "masked": True,
            "mask_reason": "hidden for your role",
            "hotspots": [],
        }

    if metric == "litigation":
        rows = (
            await db.execute(
                text(
                    """
                    SELECT
                        lp.village,
                        COUNT(cc.case_id) AS pending_cases,
                        ROUND(SUM(lp.area_hectares)::numeric, 2) AS total_area_ha,
                        ROUND((COUNT(cc.case_id) / GREATEST(SUM(lp.area_hectares), 0.1))::numeric, 3) AS intensity_score
                    FROM land_parcels lp
                    LEFT JOIN court_cases cc ON cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING'
                    GROUP BY lp.village
                    ORDER BY intensity_score DESC
                    LIMIT 10
                    """
                )
            )
        ).mappings().all()
        hotspots = [
            {
                "village": r["village"],
                "pending_cases": int(r["pending_cases"] or 0),
                "total_area_ha": float(r["total_area_ha"] or 0),
                "intensity_score": float(r["intensity_score"] or 0),
                "risk_band": "HIGH" if float(r["intensity_score"] or 0) >= 0.5 else "MODERATE",
            }
            for r in rows
        ]
    else:
        rows = (
            await db.execute(
                text(
                    """
                    SELECT
                        MIN(village) AS village,
                        COUNT(*) AS parcel_count,
                        ROUND(AVG(COALESCE(ndvi_degradation, 0))::numeric, 4) AS avg_degradation,
                        ROUND(AVG(COALESCE(circle_rate_var_pct, 0))::numeric, 2) AS avg_circle_var_pct
                    FROM land_parcels
                    GROUP BY LOWER(village)
                    ORDER BY avg_degradation DESC
                    LIMIT 10
                    """
                )
            )
        ).mappings().all()
        hotspots = [
            {
                "village": r["village"],
                "parcel_count": int(r["parcel_count"]),
                "intensity_score": float(r["avg_degradation"] or 0),
                "avg_circle_var_pct": float(r["avg_circle_var_pct"] or 0),
                "risk_band": "HIGH" if float(r["avg_degradation"] or 0) >= 0.20 else "MODERATE",
            }
            for r in rows
        ]

    return {
        "district": "Indore",
        "metric": metric,
        "masked": False,
        "badge": "DEMO",
        "hotspots": hotspots,
    }


@router.get("/villages/compare")
async def compare_indore_villages(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    masked = current_user.role in MASKED_ROLES
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    MIN(lp.village) AS village,
                    COUNT(*) AS total_parcels,
                    ROUND(SUM(lp.area_hectares)::numeric, 3) AS total_area_ha,
                    ROUND(100.0 * SUM(CASE WHEN lp.land_use = 'AGRICULTURAL' THEN 1 ELSE 0 END) / GREATEST(COUNT(*), 1), 1) AS agri_pct,
                    ROUND(100.0 * SUM(CASE WHEN lp.cadastral_verified THEN 1 ELSE 0 END) / GREATEST(COUNT(*), 1), 1) AS verified_pct,
                    ROUND(AVG(COALESCE(lp.ndvi_degradation, 0))::numeric, 3) AS avg_ndvi_deg,
                    SUM(CASE WHEN COALESCE(lp.is_demo, TRUE) = FALSE THEN 1 ELSE 0 END) AS real_count,
                    COALESCE(MAX(cc_agg.pending_cases), 0) AS pending_cases
                FROM land_parcels lp
                LEFT JOIN (
                    SELECT LOWER(lp2.village) AS v_key, COUNT(*) AS pending_cases
                    FROM court_cases cc
                    JOIN land_parcels lp2 ON lp2.parcel_id = cc.parcel_id
                    WHERE cc.status = 'PENDING'
                    GROUP BY LOWER(lp2.village)
                ) cc_agg ON cc_agg.v_key = LOWER(lp.village)
                GROUP BY LOWER(lp.village)
                ORDER BY total_parcels DESC, MIN(lp.village)
                """
            )
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "cases_masked": masked,
        "mask_reason": "hidden for your role" if masked else None,
        "villages": [
            {
                "village": r["village"],
                "total_parcels": int(r["total_parcels"]),
                "total_area_ha": float(r["total_area_ha"] or 0),
                "agri_pct": float(r["agri_pct"] or 0),
                "verified_pct": float(r["verified_pct"] or 0),
                "avg_ndvi_deg": float(r["avg_ndvi_deg"] or 0),
                "pending_cases": None if masked else int(r["pending_cases"] or 0),
                "badge": "REAL" if int(r["real_count"]) == int(r["total_parcels"]) else "DEMO",
            }
            for r in rows
        ],
    }


@router.get("/explain/{ulpin}")
async def explain_parcel_scores(
    ulpin: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = (
        await db.execute(
            text(
                """
                SELECT
                    lp.ulpin, lp.village, COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.area_hectares, lp.owner_count, lp.cadastral_verified,
                    COALESCE(lp.ndvi_degradation, 0.1) AS ndvi_degradation,
                    COALESCE(lp.dist_infra_km, 1.0) AS dist_infra_km,
                    COALESCE(lp.circle_rate_var_pct, 10.0) AS circle_rate_var_pct,
                    COALESCE(lp.canal_irrigation, 0.0) AS canal_irrigation,
                    COALESCE(lp.is_demo, TRUE) AS is_demo,
                    (SELECT COUNT(*) FROM court_cases cc WHERE cc.parcel_id = lp.parcel_id AND cc.status = 'PENDING') AS pending_cases
                FROM land_parcels lp
                WHERE lp.ulpin = :u
                """
            ),
            {"u": ulpin},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail=f"Parcel {ulpin} not found.")

    # Eq. 3.1 Diversion Probability breakdown
    d_km = max(float(row["dist_infra_km"]), 0.05)
    t_intercept = -2.0
    t_ndvi = 3.0 * float(row["ndvi_degradation"])
    t_prox = 2.0 / d_km
    t_circle = 0.02 * float(row["circle_rate_var_pct"])
    t_irr = -1.5 * float(row["canal_irrigation"])
    logit = t_intercept + t_ndvi + t_prox + t_circle + t_irr
    diversion_prob = round(1.0 / (1.0 + math.exp(-logit)), 4)

    # Eq. 3.2 DHI breakdown (role-masked if PUBLIC/INDUSTRY_EXPERT)
    masked = current_user.role in MASKED_ROLES
    unverified_term = round(0.3 * (0.0 if row["cadastral_verified"] else 1.0), 3)
    frag_term = round(0.2 * math.log(1.0 + int(row["owner_count"])), 3)

    if masked:
        dhi_section: dict[str, Any] = {
            "masked": True,
            "mask_reason": "hidden for your role",
            "score": None,
            "factors": {
                "litigation": "hidden for your role",
                "unverified": unverified_term,
                "fragmentation": frag_term,
            },
        }
    else:
        lit_term = round(0.5 * (int(row["pending_cases"] or 0) / max(float(row["area_hectares"]), 0.01)), 3)
        dhi_section = {
            "masked": False,
            "score": round(lit_term + unverified_term + frag_term, 3),
            "factors": {
                "litigation": lit_term,
                "unverified": unverified_term,
                "fragmentation": frag_term,
            },
        }

    return {
        "ulpin": row["ulpin"],
        "village": row["village"],
        "khasra_number": row["khasra_number"],
        "badge": "DEMO" if row["is_demo"] else "REAL",
        "diversion_explanation": {
            "probability": diversion_prob,
            "logit": round(logit, 4),
            "contributions": [
                {"factor": "Intercept (b0)", "value": round(t_intercept, 4)},
                {"factor": "NDVI Degradation (b1 * dNDVI)", "value": round(t_ndvi, 4)},
                {"factor": "Infra Proximity (b2 / d_km)", "value": round(t_prox, 4)},
                {"factor": "Circle Rate Variance (b3 * dV)", "value": round(t_circle, 4)},
                {"factor": "Canal Irrigation Offset (-b4 * C)", "value": round(t_irr, 4)},
            ],
        },
        "dhi_explanation": dhi_section,
        "disclaimer": "Advisory explainability breakdown for decision support only.",
    }
