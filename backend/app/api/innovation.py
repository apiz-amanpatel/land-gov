"""Phase 6: Innovation Portal API (Hackathons, Grants, Pilot Projects, Applications, Reviews & Pilot Sites GeoJSON)."""

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/innovation", tags=["innovation"])

MANAGER_ROLES = {"POLICYMAKER", "GOVT_OFFICIAL", "INSTITUTE"}


class ProgramCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    program_type: str = Field(..., pattern="^(HACKATHON|GRANT|PILOT_PROJECT|COMPETITION)$")
    description: str = Field(..., min_length=10, max_length=2000)
    funding_inr: float = Field(default=0.0, ge=0.0)
    village: str = Field(default="Indore", max_length=100)
    lng: float = Field(default=75.8577, ge=75.4, le=76.3)
    lat: float = Field(default=22.7196, ge=22.3, le=23.1)
    deadline: date | None = None


class ApplicationCreate(BaseModel):
    team_name: str = Field(..., min_length=2, max_length=150)
    proposal_summary: str = Field(..., min_length=10, max_length=3000)


class ReviewCreate(BaseModel):
    score: int = Field(..., ge=0, le=100)
    comments: str | None = Field(default=None, max_length=1000)
    status: str = Field(default="UNDER_REVIEW", pattern="^(SUBMITTED|UNDER_REVIEW|SHORTLISTED|AWARDED|REJECTED)$")


@router.get("/programs")
async def list_programs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    p.program_id::text AS program_id, p.title, p.program_type, p.description,
                    p.funding_inr, p.status, p.village, p.deadline, p.is_demo, p.created_at,
                    ST_X(p.pilot_geom) AS lng, ST_Y(p.pilot_geom) AS lat,
                    (SELECT COUNT(*) FROM innovation_applications a WHERE a.program_id = p.program_id) AS application_count
                FROM innovation_programs p
                ORDER BY p.created_at DESC
                """
            )
        )
    ).mappings().all()

    return {
        "district": "Indore",
        "programs": [
            {
                **dict(r),
                "funding_inr": float(r["funding_inr"] or 0),
                "deadline": r["deadline"].isoformat() if r["deadline"] else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "badge": "DEMO" if r["is_demo"] else "REAL",
            }
            for r in rows
        ],
    }


@router.post("/programs", status_code=201)
async def create_program(
    payload: ProgramCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in MANAGER_ROLES and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Only policymakers, officials, institutes, or admins can create programs.")

    row = (
        await db.execute(
            text(
                """
                INSERT INTO innovation_programs
                    (title, program_type, description, funding_inr, village, pilot_geom, deadline, is_demo, created_by)
                VALUES
                    (:t, :pt, :d, :f, :v, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), :dl, FALSE, :uid)
                RETURNING program_id::text AS program_id, title, program_type, status
                """
            ),
            {
                "t": payload.title,
                "pt": payload.program_type,
                "d": payload.description,
                "f": payload.funding_inr,
                "v": payload.village,
                "lng": payload.lng,
                "lat": payload.lat,
                "dl": payload.deadline,
                "uid": str(current_user.user_id),
            },
        )
    ).mappings().first()
    await db.commit()
    return dict(row)


@router.post("/programs/{program_id}/apply", status_code=201)
async def apply_to_program(
    program_id: str,
    payload: ApplicationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    exists = (
        await db.execute(
            text("SELECT 1 FROM innovation_programs WHERE program_id::text = :pid"),
            {"pid": program_id},
        )
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Program not found.")

    row = (
        await db.execute(
            text(
                """
                INSERT INTO innovation_applications (program_id, applicant_id, team_name, proposal_summary)
                VALUES (CAST(:pid AS uuid), CAST(:uid AS uuid), :team, :prop)
                RETURNING application_id::text AS application_id, status, created_at
                """
            ),
            {
                "pid": program_id,
                "uid": str(current_user.user_id),
                "team": payload.team_name,
                "prop": payload.proposal_summary,
            },
        )
    ).mappings().first()
    await db.commit()
    return {
        "application_id": row["application_id"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


@router.get("/programs/{program_id}/applications")
async def list_program_applications(
    program_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    can_review = current_user.role in MANAGER_ROLES or current_user.is_admin
    filter_sql = "" if can_review else "AND a.applicant_id = CAST(:uid AS uuid)"
    params: dict[str, Any] = {"pid": program_id}
    if not can_review:
        params["uid"] = str(current_user.user_id)

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    a.application_id::text AS application_id, a.team_name, a.proposal_summary,
                    a.status, a.avg_score, a.created_at, u.full_name AS applicant_name
                FROM innovation_applications a
                JOIN users u ON u.user_id = a.applicant_id
                WHERE a.program_id::text = :pid {filter_sql}
                ORDER BY a.created_at DESC
                """
            ),
            params,
        )
    ).mappings().all()

    return {
        "program_id": program_id,
        "can_review": can_review,
        "applications": [
            {
                **dict(r),
                "avg_score": float(r["avg_score"]) if r["avg_score"] is not None else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ],
    }


@router.post("/applications/{application_id}/review")
async def review_application(
    application_id: str,
    payload: ReviewCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in MANAGER_ROLES and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Only reviewers (policymakers, officials, institutes, or admins) can score applications.")

    exists = (
        await db.execute(
            text("SELECT 1 FROM innovation_applications WHERE application_id::text = :aid"),
            {"aid": application_id},
        )
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Application not found.")

    await db.execute(
        text(
            """
            INSERT INTO innovation_reviews (application_id, reviewer_id, score, comments)
            VALUES (CAST(:aid AS uuid), CAST(:rid AS uuid), :sc, :cm)
            ON CONFLICT (application_id, reviewer_id) DO UPDATE
            SET score = EXCLUDED.score, comments = EXCLUDED.comments
            """
        ),
        {
            "aid": application_id,
            "rid": str(current_user.user_id),
            "sc": payload.score,
            "cm": payload.comments,
        },
    )

    avg_score = (
        await db.execute(
            text("SELECT ROUND(AVG(score)::numeric, 2) FROM innovation_reviews WHERE application_id::text = :aid"),
            {"aid": application_id},
        )
    ).scalar()

    await db.execute(
        text(
            "UPDATE innovation_applications SET avg_score = :avg, status = :st WHERE application_id::text = :aid"
        ),
        {"avg": avg_score, "st": payload.status, "aid": application_id},
    )
    await db.commit()
    return {"application_id": application_id, "avg_score": float(avg_score or 0), "status": payload.status}


@router.get("/pilots/geojson")
async def get_pilot_sites_geojson(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    program_id::text AS program_id, title, program_type, status,
                    village, funding_inr, is_demo, ST_AsGeoJSON(pilot_geom) AS geom_json
                FROM innovation_programs
                WHERE pilot_geom IS NOT NULL
                """
            )
        )
    ).mappings().all()

    features = [
        {
            "type": "Feature",
            "geometry": json.loads(r["geom_json"]),
            "properties": {
                "program_id": r["program_id"],
                "title": r["title"],
                "program_type": r["program_type"],
                "status": r["status"],
                "village": r["village"],
                "funding_inr": float(r["funding_inr"] or 0),
                "badge": "DEMO" if r["is_demo"] else "REAL",
            },
        }
        for r in rows
    ]
    return {"type": "FeatureCollection", "features": features}
