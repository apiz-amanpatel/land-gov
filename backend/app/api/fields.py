"""Real khasra fields of Indore with the farmland building-pressure score and PDF reports."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.cadastral import get_cadastral_field_report, render_khasra_report_pdf

router = APIRouter(prefix="/fields", tags=["real-cadastral"])
CARD = Path(__file__).resolve().parents[1] / "ml_models" / "conversion_card.json"
SOURCE = ("Boundaries: MP Bhulekh WebGIS via ramSeraph/indian_cadastrals. Land cover: Bhuvan SISDP 2016-19. "
          "Buildings: Google Open Buildings 2023. Research copy, not a legal land record.")
COLS = ("ulpin, khasra_no, village, tehsil, village_code, land_cover_2016_19, area_ha, "
        "building_share_2023, pressure")


def collection(rows) -> dict:
    return {"type": "FeatureCollection", "source": SOURCE, "features": [
        {"type": "Feature", "geometry": json.loads(r["g"]),
         "properties": {k: v for k, v in r.items() if k != "g"}} for r in rows]}


@router.get("/card")
def card() -> dict:
    return json.loads(CARD.read_text())


@router.get("/villages")
async def villages(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = await db.execute(text(
        "SELECT village_code, village, tehsil, count(*) AS fields FROM cadastral_fields "
        "GROUP BY 1,2,3 ORDER BY tehsil, village"))
    return [dict(r) for r in rows.mappings()]


@router.get("")
async def fields(village_code: str = Query(..., max_length=12), khasra: str | None = Query(None, max_length=80),
                 db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(text(
        f"SELECT {COLS}, ST_AsGeoJSON(geometry, 6) AS g FROM cadastral_fields WHERE village_code = :v "
        "AND (CAST(:k AS text) IS NULL OR khasra_no = :k) LIMIT 6000"), {"v": village_code, "k": khasra})).mappings().all()
    if not rows:
        raise HTTPException(status_code=404, detail="No fields found for this village or khasra number.")
    return collection(rows)


@router.get("/{ulpin}/report")
async def field_report(ulpin: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Public real khasra report (zero owner PII, court cases always masked)."""
    report = await get_cadastral_field_report(db, ulpin=ulpin, role="PUBLIC")
    if not report:
        raise HTTPException(status_code=404, detail=f"Real khasra with ULPIN '{ulpin}' not found.")
    return report


@router.get("/{ulpin}/report.pdf")
async def field_report_pdf(ulpin: str, db: AsyncSession = Depends(get_db)) -> Response:
    """Downloadable A4 PDF report for a real khasra (zero owner PII, court cases masked)."""
    report = await get_cadastral_field_report(db, ulpin=ulpin, role="PUBLIC")
    if not report:
        raise HTTPException(status_code=404, detail=f"Real khasra with ULPIN '{ulpin}' not found.")
    pdf_bytes = render_khasra_report_pdf(report)
    safe_khasra = str(report["parcel"]["khasra_number"]).replace("/", "-")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="khasra_{report["parcel"]["village"]}_{safe_khasra}.pdf"'
        },
    )
