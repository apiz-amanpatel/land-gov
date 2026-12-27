"""Phase C: Bhulekh-Style Land Records (Khasra / B-1), CSV Import, Maker-Checker & Immutable History."""

import csv
import io
import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/land-records", tags=["land-records"])

OFFICIAL_ROLES = {"GOVT_OFFICIAL", "POLICYMAKER"}
MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}

OFFICIAL_LINKS = {
    "mp_bhulekh": "https://webgis2.mpbhulekh.gov.in/",
    "igrmp_registration": "https://www.mpigr.gov.in/",
    "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
}

NOT_CERTIFIED_NOTICE = (
    "NOT A CERTIFIED COPY — Academic prototype display only. "
    "Obtain certified copies from MP Bhulekh, IGRMP, or eCourts India."
)


def _is_official(user: User) -> bool:
    return user.role in OFFICIAL_ROLES or user.is_admin


class LandRecordCreate(BaseModel):
    ulpin: str | None = Field(default=None, max_length=20)
    village: str = Field(..., min_length=2, max_length=120)
    khasra_number: str = Field(..., min_length=1, max_length=64)
    khata_number: str | None = Field(default=None, max_length=64)
    owner_count: int = Field(default=1, ge=0, le=500)
    land_use: str = Field(default="AGRICULTURAL", max_length=40)
    area_hectares: float = Field(..., gt=0, le=100000)
    mutation_status: str = Field(default="NONE", pattern="^(NONE|PENDING|APPROVED|REJECTED)$")
    mutation_note: str | None = Field(default=None, max_length=1000)
    diversion_status: str = Field(default="AGRICULTURAL", pattern="^(AGRICULTURAL|APPLIED|DIVERTED|NA)$")
    encumbrance_notes: str | None = Field(default=None, max_length=1000)
    revenue_court_status: str = Field(default="CLEAR", pattern="^(CLEAR|PENDING|DISPOSED|STAY_ORDER)$")
    land_revenue_dues_inr: float = Field(default=0.0, ge=0)
    source: str = Field(..., min_length=3, max_length=200)
    is_demo: bool = Field(default=False)


class LandRecordReview(BaseModel):
    decision: str = Field(..., pattern="^(APPROVE|REJECT)$")
    reviewer_note: str | None = Field(default=None, max_length=500)


def _serialize_record(r: Any, masked: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "record_id": r["record_id"],
        "ulpin": r["ulpin"] or "",
        "village": r["village"],
        "khasra_number": r["khasra_number"],
        "khata_number": r["khata_number"] or "",
        "owner_count": int(r["owner_count"]),
        "land_use": r["land_use"],
        "area_hectares": float(r["area_hectares"]),
        "mutation_status": r["mutation_status"],
        "mutation_note": r["mutation_note"],
        "diversion_status": r["diversion_status"],
        "land_revenue_dues_inr": float(r["land_revenue_dues_inr"] or 0),
        "source": r["source"],
        "badge": "DEMO" if r["is_demo"] else "REAL",
        "workflow_status": r["workflow_status"],
        "maker_id": r["maker_id"],
        "checker_id": r["checker_id"],
        "reviewer_note": r["reviewer_note"],
        "version": int(r["version"] or 1),
        "approved_at": r["approved_at"].isoformat() if r["approved_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "official_links": OFFICIAL_LINKS,
        "certification_notice": NOT_CERTIFIED_NOTICE,
    }
    if masked:
        out["cases_masked"] = True
        out["mask_reason"] = "hidden for your role"
        out["revenue_court_status"] = "hidden for your role"
        out["encumbrance_notes"] = "hidden for your role"
    else:
        out["cases_masked"] = False
        out["revenue_court_status"] = r["revenue_court_status"]
        out["encumbrance_notes"] = r["encumbrance_notes"] or ""
    return out


@router.get("")
async def list_land_records(
    village: str | None = Query(default=None),
    khasra: str | None = Query(default=None),
    workflow_status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    official = _is_official(current_user)
    masked = current_user.role in MASKED_ROLES
    clauses: list[str] = []
    params: dict[str, Any] = {}

    if not official:
        clauses.append("workflow_status = 'APPROVED'")
    elif workflow_status and workflow_status.strip():
        clauses.append("workflow_status = UPPER(:ws)")
        params["ws"] = workflow_status.strip()

    if village and village.strip():
        clauses.append("LOWER(village) LIKE LOWER(:v)")
        params["v"] = f"%{village.strip()}%"
    if khasra and khasra.strip():
        clauses.append("LOWER(khasra_number) LIKE LOWER(:k)")
        params["k"] = f"%{khasra.strip()}%"

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = (
        await db.execute(
            text(
                f"""
                SELECT record_id::text AS record_id, ulpin, village, khasra_number,
                       khata_number, owner_count, land_use, area_hectares,
                       mutation_status, mutation_note, diversion_status,
                       encumbrance_notes, revenue_court_status, land_revenue_dues_inr,
                       source, is_demo, workflow_status,
                       maker_id::text AS maker_id, checker_id::text AS checker_id,
                       reviewer_note, version, approved_at, created_at
                FROM land_record_entries
                {where_sql}
                ORDER BY updated_at DESC
                LIMIT 200
                """
            ),
            params,
        )
    ).mappings().all()

    return {
        "certification_notice": NOT_CERTIFIED_NOTICE,
        "can_edit": official,
        "records": [_serialize_record(r, masked=masked) for r in rows],
    }


@router.get("/{record_id}")
async def get_land_record_detail(
    record_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    official = _is_official(current_user)
    masked = current_user.role in MASKED_ROLES
    r = (
        await db.execute(
            text(
                """
                SELECT record_id::text AS record_id, ulpin, village, khasra_number,
                       khata_number, owner_count, land_use, area_hectares,
                       mutation_status, mutation_note, diversion_status,
                       encumbrance_notes, revenue_court_status, land_revenue_dues_inr,
                       source, is_demo, workflow_status,
                       maker_id::text AS maker_id, checker_id::text AS checker_id,
                       reviewer_note, version, approved_at, created_at
                FROM land_record_entries
                WHERE record_id = CAST(:rid AS uuid)
                """
            ),
            {"rid": str(record_id)},
        )
    ).mappings().first()
    if not r or (not official and r["workflow_status"] != "APPROVED"):
        raise HTTPException(status_code=404, detail="Land record not found.")

    hist_rows = (
        await db.execute(
            text(
                """
                SELECT history_id, version, snapshot, approved_by::text AS approved_by, approved_at
                FROM land_record_history
                WHERE record_id = CAST(:rid AS uuid)
                ORDER BY version DESC
                """
            ),
            {"rid": str(record_id)},
        )
    ).mappings().all()

    history = []
    for h in hist_rows:
        snap = h["snapshot"] if isinstance(h["snapshot"], dict) else {}
        if masked:
            snap = {
                **snap,
                "revenue_court_status": "hidden for your role",
                "encumbrance_notes": "hidden for your role",
            }
        history.append(
            {
                "history_id": int(h["history_id"]),
                "version": int(h["version"]),
                "approved_by": h["approved_by"],
                "approved_at": h["approved_at"].isoformat() if h["approved_at"] else None,
                "snapshot": snap,
            }
        )

    return {
        "record": _serialize_record(r, masked=masked),
        "history": history,
        "b1_summary": {
            "khata_number": r["khata_number"] or "Not specified",
            "village": r["village"],
            "khasra_number": r["khasra_number"],
            "area_hectares": float(r["area_hectares"]),
            "land_revenue_dues_inr": float(r["land_revenue_dues_inr"] or 0),
            "certification_notice": NOT_CERTIFIED_NOTICE,
        },
        "official_links": OFFICIAL_LINKS,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_land_record(
    payload: LandRecordCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not _is_official(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized officials or admins can enter land records.",
        )

    parcel_id = None
    if payload.ulpin:
        parcel_id = (
            await db.execute(
                text("SELECT parcel_id::text FROM land_parcels WHERE ulpin = :u LIMIT 1"),
                {"u": payload.ulpin.strip()},
            )
        ).scalar()

    row = (
        await db.execute(
            text(
                """
                INSERT INTO land_record_entries (
                    parcel_id, ulpin, village, khasra_number, khata_number,
                    owner_count, land_use, area_hectares, mutation_status, mutation_note,
                    diversion_status, encumbrance_notes, revenue_court_status,
                    land_revenue_dues_inr, source, is_demo, workflow_status, maker_id
                )
                VALUES (
                    CAST(:pid AS uuid), :u, :v, :kn, :kh,
                    :oc, UPPER(:lu), :area, :ms, :mn,
                    :ds, :enc, :rcs,
                    :dues, :src, :demo, 'PENDING_APPROVAL', CAST(:uid AS uuid)
                )
                RETURNING record_id::text AS record_id, village, khasra_number, workflow_status, version
                """
            ),
            {
                "pid": parcel_id,
                "u": payload.ulpin.strip() if payload.ulpin else None,
                "v": payload.village.strip(),
                "kn": payload.khasra_number.strip(),
                "kh": payload.khata_number.strip() if payload.khata_number else None,
                "oc": payload.owner_count,
                "lu": payload.land_use.strip(),
                "area": payload.area_hectares,
                "ms": payload.mutation_status,
                "mn": payload.mutation_note,
                "ds": payload.diversion_status,
                "enc": payload.encumbrance_notes,
                "rcs": payload.revenue_court_status,
                "dues": payload.land_revenue_dues_inr,
                "src": payload.source.strip(),
                "demo": payload.is_demo,
                "uid": str(current_user.user_id),
            },
        )
    ).mappings().first()

    await log_audit(
        db,
        action="LAND_RECORD_CREATE",
        user_id=current_user.user_id,
        entity="land_record_entries",
        entity_id=row["record_id"],
        details={"village": payload.village, "khasra_number": payload.khasra_number, "status": "PENDING_APPROVAL"},
    )
    await db.commit()
    return dict(row)


@router.post("/import-csv", status_code=status.HTTP_201_CREATED)
async def import_land_records_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not _is_official(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized officials or admins can import land record CSV files.",
        )
    raw = await file.read(2 * 1024 * 1024)
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid CSV file: {exc}")

    inserted = 0
    errors: list[dict[str, Any]] = []
    for idx, row in enumerate(reader, start=2):
        try:
            village = (row.get("village") or "").strip()
            khasra = (row.get("khasra_number") or "").strip()
            area = float(row.get("area_hectares") or 0)
            source = (row.get("source") or f"CSV Import ({file.filename})").strip()
            if not village or not khasra or area <= 0:
                raise ValueError("village, khasra_number, and positive area_hectares are required")
            await db.execute(
                text(
                    """
                    INSERT INTO land_record_entries (
                        ulpin, village, khasra_number, khata_number,
                        owner_count, land_use, area_hectares, mutation_status,
                        diversion_status, revenue_court_status, land_revenue_dues_inr,
                        source, is_demo, workflow_status, maker_id
                    )
                    VALUES (
                        :u, :v, :kn, :kh,
                        :oc, UPPER(:lu), :area, :ms,
                        :ds, :rcs, :dues,
                        :src, :demo, 'PENDING_APPROVAL', CAST(:uid AS uuid)
                    )
                    """
                ),
                {
                    "u": (row.get("ulpin") or "").strip() or None,
                    "v": village,
                    "kn": khasra,
                    "kh": (row.get("khata_number") or "").strip() or None,
                    "oc": int(row.get("owner_count") or 1),
                    "lu": (row.get("land_use") or "AGRICULTURAL").strip(),
                    "area": area,
                    "ms": (row.get("mutation_status") or "NONE").strip().upper(),
                    "ds": (row.get("diversion_status") or "AGRICULTURAL").strip().upper(),
                    "rcs": (row.get("revenue_court_status") or "CLEAR").strip().upper(),
                    "dues": float(row.get("land_revenue_dues_inr") or 0),
                    "src": source,
                    "demo": str(row.get("is_demo") or "false").strip().lower() in ("true", "1", "yes"),
                    "uid": str(current_user.user_id),
                },
            )
            inserted += 1
        except Exception as exc:
            errors.append({"row": idx, "error": str(exc)})

    await log_audit(
        db,
        action="LAND_RECORD_CSV_IMPORT",
        user_id=current_user.user_id,
        entity="land_record_entries",
        details={"filename": file.filename, "inserted": inserted, "errors": len(errors)},
    )
    await db.commit()
    return {"inserted": inserted, "errors": errors, "workflow_status": "PENDING_APPROVAL"}


@router.post("/{record_id}/review")
async def review_land_record(
    record_id: UUID,
    payload: LandRecordReview,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not _is_official(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized checkers can review land records.",
        )

    rec = (
        await db.execute(
            text(
                """
                SELECT record_id::text AS record_id, ulpin, village, khasra_number,
                       khata_number, owner_count, land_use, area_hectares,
                       mutation_status, mutation_note, diversion_status,
                       encumbrance_notes, revenue_court_status, land_revenue_dues_inr,
                       source, is_demo, workflow_status, maker_id::text AS maker_id, version
                FROM land_record_entries
                WHERE record_id = CAST(:rid AS uuid)
                """
            ),
            {"rid": str(record_id)},
        )
    ).mappings().first()

    if not rec:
        raise HTTPException(status_code=404, detail="Land record not found.")

    if rec["maker_id"] and rec["maker_id"] == str(current_user.user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maker-checker violation: you cannot approve or reject your own entry.",
        )

    next_status = "APPROVED" if payload.decision == "APPROVE" else "REJECTED"
    next_version = int(rec["version"] or 1) + (1 if next_status == "APPROVED" and rec["workflow_status"] == "APPROVED" else 0)

    await db.execute(
        text(
            """
            UPDATE land_record_entries
            SET workflow_status = CAST(:st AS varchar),
                checker_id = CAST(:cid AS uuid),
                reviewer_note = :note,
                version = :ver,
                approved_at = CASE WHEN CAST(:st AS varchar) = 'APPROVED' THEN now() ELSE approved_at END,
                updated_at = now()
            WHERE record_id = CAST(:rid AS uuid)
            """
        ),
        {
            "st": next_status,
            "cid": str(current_user.user_id),
            "note": payload.reviewer_note,
            "ver": next_version,
            "rid": str(record_id),
        },
    )

    if next_status == "APPROVED":
        snapshot = {
            "village": rec["village"],
            "khasra_number": rec["khasra_number"],
            "khata_number": rec["khata_number"],
            "area_hectares": float(rec["area_hectares"]),
            "land_use": rec["land_use"],
            "mutation_status": rec["mutation_status"],
            "diversion_status": rec["diversion_status"],
            "revenue_court_status": rec["revenue_court_status"],
            "encumbrance_notes": rec["encumbrance_notes"],
            "land_revenue_dues_inr": float(rec["land_revenue_dues_inr"] or 0),
            "source": rec["source"],
            "is_demo": bool(rec["is_demo"]),
        }
        await db.execute(
            text(
                """
                INSERT INTO land_record_history (record_id, version, snapshot, approved_by)
                VALUES (CAST(:rid AS uuid), :ver, CAST(:snap AS jsonb), CAST(:cid AS uuid))
                """
            ),
            {
                "rid": str(record_id),
                "ver": next_version,
                "snap": json.dumps(snapshot),
                "cid": str(current_user.user_id),
            },
        )

    await log_audit(
        db,
        action=f"LAND_RECORD_{next_status}",
        user_id=current_user.user_id,
        entity="land_record_entries",
        entity_id=str(record_id),
        details={"decision": payload.decision, "note": payload.reviewer_note},
    )
    await db.commit()
    return {
        "record_id": str(record_id),
        "workflow_status": next_status,
        "version": next_version,
        "checker_id": str(current_user.user_id),
    }
