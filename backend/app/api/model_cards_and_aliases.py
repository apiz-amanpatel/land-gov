"""Model Governance Cards API & Cadastral Import Path Aliases (Indore District)."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cadastral_import import (
    ImportCommitRequest,
    commit_cadastral_import,
    preview_cadastral_import,
)
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User

router = APIRouter(tags=["model-governance-and-aliases"])

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


@router.get("/models/cards")
async def list_model_cards(
    current_user: User = Depends(get_current_user),
):
    """Return all trained ML model cards (*_card.json) and audit_summary.json from backend/models/."""
    cards: list[dict[str, Any]] = []
    audit_summary: dict[str, Any] | None = None

    if MODELS_DIR.exists():
        for p in sorted(MODELS_DIR.glob("*_card.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                cards.append(
                    {
                        "file": p.name,
                        "model_name": p.name.replace("_card.json", ""),
                        "card": data,
                    }
                )
            except Exception as exc:
                cards.append({"file": p.name, "error": str(exc)})

        audit_path = MODELS_DIR / "audit_summary.json"
        if audit_path.exists():
            try:
                audit_summary = json.loads(audit_path.read_text(encoding="utf-8"))
            except Exception:
                audit_summary = None

    return {
        "district": "Indore",
        "models_dir": str(MODELS_DIR),
        "card_count": len(cards),
        "cards": cards,
        "audit_summary": audit_summary,
        "deterministic_baselines": {
            "diversion_eq_3_1": "Retained as transparent baseline alongside supervised ML.",
            "dhi_eq_3_2": "Retained as deterministic index (DHI = 1.898 on A, B, C); do not replace with ML until real labeled parcel court-case data is available.",
        },
    }


# Canonical aliases for /api/v1/cadastral/import/* -> /api/v1/parcels/import/*
@router.post("/cadastral/import/preview")
async def cadastral_import_preview_alias(
    file: UploadFile = File(...),
    source_srid: int = Form(4326),
    default_village: str = Form("Indore"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await preview_cadastral_import(
        file=file,
        source_srid=source_srid,
        default_village=default_village,
        db=db,
        current_user=current_user,
    )


@router.post("/cadastral/import/commit")
async def cadastral_import_commit_alias(
    payload: ImportCommitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await commit_cadastral_import(
        payload=payload,
        db=db,
        current_user=current_user,
    )
