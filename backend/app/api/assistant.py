"""Phase 3: AI Research Assistant, Role/Location Recommendations & Bilingual Summaries (Indore District)."""

import logging
import os
import re
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.services.cadastral import get_cadastral_field_report

logger = logging.getLogger(__name__)

router = APIRouter(tags=["assistant"])

MASKED_ROLES = {"PUBLIC", "INDUSTRY_EXPERT"}


class SynthesizeRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    top_k: int = Field(default=5, ge=1, le=12)


class ForecastRequest(BaseModel):
    village: str = Field(default="Rau", max_length=100)
    horizon_years: int = Field(default=3, ge=1, le=10)


class CompareScenariosRequest(BaseModel):
    run_ids: list[str] = Field(..., min_length=2, max_length=5)


def _tokenize(text_val: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", text_val.lower())}


def _resolve_llm_config() -> tuple[str, str, str]:
    """Return (api_key, endpoint, chat_model) preferring GEMINI_API_KEY, then GROK/XAI, then OPENAI."""
    gemini_key = (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    grok_key = (
        settings.grok_api_key
        or settings.xai_api_key
        or os.environ.get("GROK_API_KEY", "")
        or os.environ.get("XAI_API_KEY", "")
    ).strip()
    openai_key = (settings.openai_api_key or os.environ.get("OPENAI_API_KEY", "")).strip()
    configured_model = (settings.chat_model or os.environ.get("CHAT_MODEL", "")).strip()

    if gemini_key:
        return (
            gemini_key,
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            configured_model or "gemini-2.5-flash",
        )
    if grok_key:
        return (
            grok_key,
            "https://api.x.ai/v1/chat/completions",
            configured_model or "grok-3-mini",
        )
    if openai_key:
        return (
            openai_key,
            "https://api.openai.com/v1/chat/completions",
            configured_model or "gpt-4o-mini",
        )
    return "", "", ""


@router.post("/assistant/synthesize")
async def synthesize_literature(
    payload: SynthesizeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synthesize stored repository documents with inline citations.
    Uses GEMINI_API_KEY, GROK_API_KEY, or OPENAI_API_KEY if configured in .env;
    otherwise runs deterministic no-key extractive mode.
    Returns 'not enough evidence' when stored sources are weak or unmatched.
    """
    q_tokens = _tokenize(payload.question)
    if not q_tokens:
        return {
            "mode": "EXTRACTIVE_NO_KEY",
            "sufficient_evidence": False,
            "answer": "Not enough evidence in stored documents to answer this query.",
            "citations": [],
        }

    is_public = current_user.role == "PUBLIC"
    public_filter = "AND d.is_public = TRUE" if is_public else ""

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    dc.chunk_id::text AS chunk_id,
                    d.doc_id::text AS doc_id,
                    d.title,
                    d.doc_type,
                    dc.section_ref,
                    dc.content
                FROM document_chunks dc
                JOIN documents d ON d.doc_id = dc.doc_id
                WHERE 1=1 {public_filter}
                LIMIT 200
                """
            )
        )
    ).mappings().all()

    scored = []
    for r in rows:
        content = r["content"] or ""
        c_tokens = _tokenize(content + " " + (r["title"] or ""))
        overlap = len(q_tokens & c_tokens)
        if overlap > 0:
            score = overlap / max(len(q_tokens), 1)
            scored.append((score, overlap, r))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top_hits = [item for item in scored[: payload.top_k] if item[0] >= 0.25]

    if not top_hits:
        return {
            "mode": "EXTRACTIVE_NO_KEY",
            "sufficient_evidence": False,
            "answer": "Not enough evidence in stored repository documents to support a grounded synthesis for this query.",
            "citations": [],
            "disclaimer": "Advisory synthesis only; no external facts invented.",
        }

    citations = [
        {
            "doc_id": r["doc_id"],
            "chunk_id": r["chunk_id"],
            "title": r["title"],
            "doc_type": r["doc_type"],
            "section_ref": r["section_ref"],
            "relevance": round(score, 3),
            "excerpt": (r["content"] or "")[:280].strip(),
        }
        for score, _, r in top_hits
    ]

    api_key, endpoint, chat_model = _resolve_llm_config()
    llm_error: str | None = None

    if api_key and endpoint:
        context_block = "\n\n".join(
            f"[{i + 1}] {c['title']} ({c['doc_type']}): {c['excerpt']}"
            for i, c in enumerate(citations)
        )
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": chat_model,
                        "temperature": 0.1,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "You are a land governance research assistant for Indore District. "
                                    "Answer ONLY using the provided excerpts and cite them as [1], [2], etc. "
                                    "If the excerpts are insufficient, say 'Not enough evidence'."
                                ),
                            },
                            {
                                "role": "user",
                                "content": f"Question: {payload.question}\n\nSources:\n{context_block}",
                            },
                        ],
                    },
                )
                resp.raise_for_status()
                llm_text = resp.json()["choices"][0]["message"]["content"]
            return {
                "mode": f"LLM ({chat_model})",
                "sufficient_evidence": True,
                "answer": llm_text,
                "citations": citations,
                "disclaimer": "Grounded strictly in stored repository documents.",
            }
        except Exception as exc:
            llm_error = f"{type(exc).__name__}: {str(exc)[:140]}"
            logger.warning("LLM synthesis failed for model=%s: %s", chat_model, llm_error)

    bullets = [
        f"[{i + 1}] {c['title']} ({c['doc_type']}): {c['excerpt']}"
        for i, c in enumerate(citations)
    ]
    extractive_answer = (
        "Extractive synthesis from stored repository documents (no-key mode):\n"
        + "\n".join(bullets)
    )
    disclaimer = (
        f"Fallback extractive mode (LLM '{chat_model}' failed: {llm_error}). Only stored excerpts are returned."
        if llm_error
        else "Deterministic extractive mode (no LLM key configured). Only stored excerpts are returned."
    )
    return {
        "mode": "EXTRACTIVE_NO_KEY",
        "sufficient_evidence": True,
        "answer": extractive_answer,
        "citations": citations,
        "disclaimer": disclaimer,
    }


@router.post("/assistant/forecast")
async def forecast_village_ndvi_trend(
    payload: ForecastRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Simple transparent OLS linear trend forecast of mean village NDVI."""
    rows = (
        await db.execute(
            text(
                """
                SELECT h.year, AVG(h.ndvi_mean) AS mean_ndvi, COUNT(*) AS obs_count
                FROM parcel_ndvi_history h
                JOIN land_parcels lp ON lp.parcel_id = h.parcel_id
                WHERE LOWER(lp.village) LIKE LOWER(:v)
                GROUP BY h.year
                ORDER BY h.year
                """
            ),
            {"v": f"%{payload.village.strip()}%"},
        )
    ).mappings().all()

    if len(rows) < 2:
        return {
            "village": payload.village,
            "sufficient_evidence": False,
            "message": "Not enough evidence: at least 2 historical years of NDVI records are required for forecasting.",
            "history": [],
            "forecast": [],
        }

    xs = [int(r["year"]) for r in rows]
    ys = [float(r["mean_ndvi"]) for r in rows]
    n = len(xs)
    x_bar = sum(xs) / n
    y_bar = sum(ys) / n
    denom = sum((x - x_bar) ** 2 for x in xs) or 1.0
    slope = sum((x - x_bar) * (y - y_bar) for x, y in zip(xs, ys)) / denom
    intercept = y_bar - slope * x_bar

    last_year = max(xs)
    forecast = [
        {
            "year": last_year + k,
            "predicted_ndvi": round(max(0.0, min(1.0, intercept + slope * (last_year + k))), 4),
        }
        for k in range(1, payload.horizon_years + 1)
    ]

    return {
        "village": payload.village,
        "sufficient_evidence": True,
        "formula": "Ordinary Least Squares (OLS): NDVI(t) = intercept + slope * t",
        "slope_per_year": round(slope, 5),
        "assumptions": [
            "Assumes linear continuation of historical village-mean NDVI.",
            "Does not account for sudden monsoon anomalies or zoning shocks.",
        ],
        "history": [{"year": int(r["year"]), "mean_ndvi": round(float(r["mean_ndvi"]), 4)} for r in rows],
        "forecast": forecast,
    }


@router.post("/assistant/compare-scenarios")
async def compare_simulation_scenarios(
    payload: CompareScenariosRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            text(
                """
                SELECT run_id::text AS run_id, model, status, parameters, result, created_at
                FROM simulation_runs
                WHERE run_id::text = ANY(:ids)
                ORDER BY created_at DESC
                """
            ),
            {"ids": payload.run_ids},
        )
    ).mappings().all()

    if len(rows) < 2:
        raise HTTPException(status_code=404, detail="Not enough evidence: at least 2 matching simulation runs required.")

    masked = current_user.role in MASKED_ROLES
    compared = []
    for r in rows:
        res_obj = dict(r["result"] or {})
        if masked and "disputes" in res_obj:
            res_obj["disputes"] = "hidden for your role"
        compared.append(
            {
                "run_id": r["run_id"],
                "model": r["model"],
                "status": r["status"],
                "parameters": r["parameters"],
                "result": res_obj,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
        )
    return {"compared_count": len(compared), "scenarios": compared}


@router.get("/search/recommendations")
async def role_location_recommendations(
    village: str = Query(default="Rau"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    is_public = current_user.role == "PUBLIC"
    public_filter = "WHERE is_public = TRUE" if is_public else ""
    docs = (
        await db.execute(
            text(
                f"""
                SELECT doc_id::text AS doc_id, title, doc_type, created_at
                FROM documents
                {public_filter}
                ORDER BY created_at DESC
                LIMIT 5
                """
            )
        )
    ).mappings().all()

    parcels = (
        await db.execute(
            text(
                """
                SELECT ulpin, village, COALESCE(khasra_number, survey_number) AS khasra_number,
                       land_use, area_hectares, COALESCE(is_demo, TRUE) AS is_demo
                FROM land_parcels
                WHERE LOWER(village) LIKE LOWER(:v)
                LIMIT 5
                """
            ),
            {"v": f"%{village.strip()}%"},
        )
    ).mappings().all()

    return {
        "role": current_user.role,
        "district": "Indore",
        "village_focus": village,
        "recommended_documents": [dict(d) for d in docs],
        "recommended_parcels": [dict(p) for p in parcels],
    }


@router.get("/summaries/parcel/{ulpin}")
async def parcel_plain_language_summary(
    ulpin: str,
    lang: str = Query(default="en", pattern="^(en|hi)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    real_report = await get_cadastral_field_report(db, ulpin=ulpin, role=current_user.role)
    if real_report:
        return {
            "ulpin": real_report["parcel"]["ulpin"],
            "lang": lang,
            "summary": real_report["plain_language"][lang],
            "badge": "REAL",
        }

    row = (
        await db.execute(
            text(
                """
                SELECT
                    lp.ulpin, lp.village, COALESCE(lp.khasra_number, lp.survey_number) AS khasra_number,
                    lp.land_use, lp.area_hectares, lp.owner_count, lp.cadastral_verified,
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

    masked = current_user.role in MASKED_ROLES
    boundary_tag_en = "DEMO BOUNDARY (not official)" if row["is_demo"] else "Registered boundary"
    boundary_tag_hi = "डेमो सीमा (आधिकारिक नहीं)" if row["is_demo"] else "पंजीकृत सीमा"

    if lang == "hi":
        dispute_text = (
            "न्यायालयीन मामलों का विवरण आपकी भूमिका के लिए छिपाया गया है (hidden for your role)।"
            if masked
            else f"इस भूमि पर वर्तमान में {int(row['pending_cases'] or 0)} लंबित न्यायालयीन प्रकरण दर्ज हैं।"
        )
        summary = (
            f"इंदौर जिले के ग्राम {row['village']} में खसरा क्रमांक {row['khasra_number']} "
            f"(ULPIN: {row['ulpin']}) का कुल क्षेत्रफल {float(row['area_hectares']):.2f} हेक्टेयर है। "
            f"भूमि उपयोग: {row['land_use']} | सह-खातेदार: {int(row['owner_count'])} | स्थिति: {boundary_tag_hi}। "
            f"{dispute_text}"
        )
    else:
        dispute_text = (
            "Court case details are hidden for your role."
            if masked
            else f"There are currently {int(row['pending_cases'] or 0)} pending court case(s) linked to this parcel."
        )
        summary = (
            f"Parcel Khasra {row['khasra_number']} (ULPIN: {row['ulpin']}) in {row['village']}, Indore District "
            f"covers {float(row['area_hectares']):.2f} hectares under {row['land_use']} land use with "
            f"{int(row['owner_count'])} recorded owner(s). Boundary status: {boundary_tag_en}. {dispute_text}"
        )

    return {
        "ulpin": row["ulpin"],
        "lang": lang,
        "badge": "DEMO" if row["is_demo"] else "REAL",
        "cases_masked": masked,
        "summary": summary,
    }
