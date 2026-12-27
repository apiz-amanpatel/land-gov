"""Phase D: PARIVESH Madhya Pradesh Project Tracker API (Indore default, ODbL attribution)."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/projects", tags=["projects"])

OFFICIAL_ROLES = {"GOVT_OFFICIAL", "POLICYMAKER"}
CONSTRUCTION_NOTICE = (
    "Environmental approval does NOT mean construction is ongoing or finished. "
    "Construction progress is tracked separately only from verified official uploads."
)


def _shorten_sector_label(raw: str | None) -> str:
    """Normalize verbose PARIVESH form/sector strings into clean, non-overlapping chart labels."""
    s = (raw or "Unspecified").strip()
    low = s.lower()
    if "minor minerals" in low or "mine lease" in low:
        return "Mining (Minor Minerals)"
    if "mining of minerals" in low:
        return "Mining of Minerals"
    if "building" in low or "construction" in low:
        return "Building & Construction"
    if "re-diversion" in low or "overhead" in low or "pipeline" in low or "ofc" in low:
        return "Linear Infra / Re-Diversion"
    if "forest clearance" in low:
        return "Forest Clearance"
    if "environment clearance form" in low:
        return "EC Application Form"
    if "industrial" in low:
        return "Industrial Projects"
    if len(s) > 28:
        return s[:25].rstrip() + "..."
    return s


class ConstructionProgressCreate(BaseModel):
    progress_status: str = Field(..., pattern="^(NOT_STARTED|ONGOING|COMPLETED|HALTED)$")
    source_name: str = Field(..., min_length=3, max_length=200)
    source_date: date
    notes: str | None = Field(default=None, max_length=1000)


@router.get("")
async def list_projects(
    district: str | None = Query(default="Indore"),
    status_filter: str | None = Query(default=None, alias="status"),
    sector: str | None = Query(default=None),
    sub_district: str | None = Query(default=None),
    year: int | None = Query(default=None, ge=2000, le=2035),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    clauses: list[str] = []
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if district and district.strip().upper() != "ALL":
        clauses.append("LOWER(p.district) LIKE LOWER(:dist)")
        params["dist"] = f"%{district.strip()}%"
    if status_filter and status_filter.strip():
        clauses.append("p.status = UPPER(:st)")
        params["st"] = status_filter.strip()
    if sector and sector.strip():
        clauses.append("LOWER(p.sector) LIKE LOWER(:sec)")
        params["sec"] = f"%{sector.strip()}%"
    if sub_district and sub_district.strip():
        clauses.append("LOWER(p.sub_district) LIKE LOWER(:sd)")
        params["sd"] = f"%{sub_district.strip()}%"
    if year is not None:
        clauses.append("EXTRACT(YEAR FROM p.application_date) = :yr")
        params["yr"] = year

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(
        (await db.execute(text(f"SELECT COUNT(*) FROM env_projects p {where_sql}"), params)).scalar() or 0
    )

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    p.proposal_id, p.proposal_number, p.project_name, p.sector, p.category,
                    p.sub_district, p.district, p.village, p.land_area_ha, p.forest_area_ha,
                    p.cost_lakhs, p.org_type, p.application_date, p.grant_date, p.status,
                    p.raw_status, p.location_precision, p.proposal_url, p.snapshot_date,
                    p.attribution, p.licence,
                    (SELECT pc.progress_status FROM project_construction_progress pc
                     WHERE pc.proposal_id = p.proposal_id
                     ORDER BY pc.source_date DESC LIMIT 1) AS construction_status
                FROM env_projects p
                {where_sql}
                ORDER BY p.application_date DESC NULLS LAST
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
    ).mappings().all()

    return {
        "notice": CONSTRUCTION_NOTICE,
        "attribution": "PARIVESH (MoEFCC) via planemad/india-environmental-approvals",
        "licence": "ODbL 1.0",
        "total": total,
        "projects": [
            {
                **dict(r),
                "application_date": r["application_date"].isoformat() if r["application_date"] else None,
                "grant_date": r["grant_date"].isoformat() if r["grant_date"] else None,
                "snapshot_date": r["snapshot_date"].isoformat() if r["snapshot_date"] else None,
                "construction_status": r["construction_status"] or "NOT_REPORTED",
                "badge": "REAL",
            }
            for r in rows
        ],
    }


@router.get("/geojson")
async def projects_geojson(
    district: str = Query(default="Indore"),
    status_filter: str | None = Query(default=None, alias="status"),
    db: AsyncSession = Depends(get_db),
):
    clauses = ["location_geom IS NOT NULL"]
    params: dict[str, Any] = {}
    if district and district.strip().upper() != "ALL":
        clauses.append("LOWER(district) LIKE LOWER(:dist)")
        params["dist"] = f"%{district.strip()}%"
    if status_filter and status_filter.strip():
        clauses.append("status = UPPER(:st)")
        params["st"] = status_filter.strip()

    rows = (
        await db.execute(
            text(
                f"""
                SELECT proposal_id, proposal_number, project_name, sector, sub_district,
                       district, status, application_date, location_precision, snapshot_date,
                       ST_AsGeoJSON(location_geom) AS geom_json
                FROM env_projects
                WHERE {' AND '.join(clauses)}
                LIMIT 500
                """
            ),
            params,
        )
    ).mappings().all()

    import json

    return {
        "type": "FeatureCollection",
        "attribution": "PARIVESH (MoEFCC) via planemad/india-environmental-approvals (ODbL 1.0)",
        "notice": CONSTRUCTION_NOTICE,
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(r["geom_json"]),
                "properties": {
                    "proposal_id": r["proposal_id"],
                    "proposal_number": r["proposal_number"],
                    "project_name": r["project_name"],
                    "sector": r["sector"],
                    "sub_district": r["sub_district"],
                    "district": r["district"],
                    "status": r["status"],
                    "location_precision": r["location_precision"],
                    "application_date": r["application_date"].isoformat() if r["application_date"] else None,
                    "snapshot_date": r["snapshot_date"].isoformat() if r["snapshot_date"] else None,
                    "badge": "REAL",
                },
            }
            for r in rows
        ],
    }


@router.get("/analytics")
async def projects_analytics(
    district: str = Query(default="Indore"),
    db: AsyncSession = Depends(get_db),
):
    where_sql = "WHERE LOWER(district) LIKE LOWER(:dist)" if district.strip().upper() != "ALL" else ""
    params = {"dist": f"%{district.strip()}%"} if district.strip().upper() != "ALL" else {}

    by_status = (
        await db.execute(
            text(f"SELECT status, COUNT(*) AS cnt FROM env_projects {where_sql} GROUP BY status ORDER BY cnt DESC"),
            params,
        )
    ).mappings().all()
    by_sector_raw = (
        await db.execute(
            text(f"SELECT sector, COUNT(*) AS cnt FROM env_projects {where_sql} GROUP BY sector ORDER BY cnt DESC LIMIT 10"),
            params,
        )
    ).mappings().all()

    # Aggregate into clean, non-overlapping sector labels for horizontal bar charts
    merged_sectors: dict[str, dict[str, Any]] = {}
    for r in by_sector_raw:
        short = _shorten_sector_label(r["sector"])
        if short not in merged_sectors:
            merged_sectors[short] = {
                "sector": short,
                "full_sector": r["sector"],
                "count": int(r["cnt"]),
            }
        else:
            merged_sectors[short]["count"] += int(r["cnt"])
    by_sector = sorted(merged_sectors.values(), key=lambda x: x["count"], reverse=True)[:8]

    by_year = (
        await db.execute(
            text(
                f"""
                SELECT EXTRACT(YEAR FROM application_date)::int AS year, COUNT(*) AS cnt
                FROM env_projects
                {where_sql + ' AND ' if where_sql else 'WHERE '}application_date IS NOT NULL
                GROUP BY year ORDER BY year ASC
                """
            ),
            params,
        )
    ).mappings().all()
    snap = (await db.execute(text("SELECT MAX(snapshot_date) FROM env_projects"))).scalar()

    return {
        "district": district,
        "snapshot_date": snap.isoformat() if snap else None,
        "attribution": "PARIVESH (MoEFCC) via planemad/india-environmental-approvals",
        "licence": "ODbL 1.0",
        "notice": CONSTRUCTION_NOTICE,
        "by_status": [{"status": r["status"], "count": int(r["cnt"])} for r in by_status],
        "by_sector": by_sector,
        "by_year": [{"year": int(r["year"]), "count": int(r["cnt"])} for r in by_year],
    }


@router.get("/{proposal_id}")
async def get_project_detail(
    proposal_id: str,
    db: AsyncSession = Depends(get_db),
):
    r = (
        await db.execute(
            text(
                """
                SELECT proposal_id, proposal_number, project_name, sector, category,
                       sub_district, district, state, village, land_area_ha, forest_area_ha,
                       cost_lakhs, org_type, application_date, grant_date, raw_status,
                       status, location_precision, proposal_url, snapshot_date, attribution, licence
                FROM env_projects
                WHERE proposal_id = :pid
                """
            ),
            {"pid": proposal_id},
        )
    ).mappings().first()
    if not r:
        raise HTTPException(status_code=404, detail="Project proposal not found.")

    prog = (
        await db.execute(
            text(
                """
                SELECT progress_status, source_name, source_date, notes, created_at
                FROM project_construction_progress
                WHERE proposal_id = :pid
                ORDER BY source_date DESC, created_at DESC
                """
            ),
            {"pid": proposal_id},
        )
    ).mappings().all()

    return {
        "notice": CONSTRUCTION_NOTICE,
        "project": {
            **dict(r),
            "application_date": r["application_date"].isoformat() if r["application_date"] else None,
            "grant_date": r["grant_date"].isoformat() if r["grant_date"] else None,
            "snapshot_date": r["snapshot_date"].isoformat() if r["snapshot_date"] else None,
            "badge": "REAL",
        },
        "construction_progress": [
            {
                **dict(p),
                "source_date": p["source_date"].isoformat() if p["source_date"] else None,
                "created_at": p["created_at"].isoformat() if p["created_at"] else None,
            }
            for p in prog
        ],
    }


@router.post("/{proposal_id}/progress", status_code=status.HTTP_201_CREATED)
async def add_construction_progress(
    proposal_id: str,
    payload: ConstructionProgressCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in OFFICIAL_ROLES and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized officials or admins can record construction progress.",
        )
    exists = (
        await db.execute(text("SELECT 1 FROM env_projects WHERE proposal_id = :pid"), {"pid": proposal_id})
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Project proposal not found.")

    await db.execute(
        text(
            """
            INSERT INTO project_construction_progress
                (proposal_id, progress_status, source_name, source_date, notes, verified_by)
            VALUES (:pid, :st, :src, :dt, :notes, CAST(:uid AS uuid))
            """
        ),
        {
            "pid": proposal_id,
            "st": payload.progress_status,
            "src": payload.source_name.strip(),
            "dt": payload.source_date,
            "notes": payload.notes,
            "uid": str(current_user.user_id),
        },
    )
    await log_audit(
        db,
        action="PROJECT_PROGRESS_ADD",
        user_id=current_user.user_id,
        entity="project_construction_progress",
        entity_id=proposal_id,
        details={"status": payload.progress_status, "source": payload.source_name},
    )
    await db.commit()
    return {"saved": True, "proposal_id": proposal_id, "progress_status": payload.progress_status}
