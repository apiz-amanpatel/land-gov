"""Database-backed overview statistics (Phase A — zero hardcoded counts, zero PII)."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/overview")
async def get_overview_stats(db: AsyncSession = Depends(get_db)):
    row = (
        await db.execute(
            text(
                """
                SELECT
                    (SELECT COUNT(*) FROM land_parcels) AS total_parcels,
                    (SELECT COUNT(*) FROM land_parcels WHERE COALESCE(is_demo, TRUE) = TRUE) AS demo_parcels,
                    (SELECT COUNT(*) FROM land_parcels WHERE COALESCE(is_demo, TRUE) = FALSE) AS real_parcels,
                    (SELECT COUNT(DISTINCT LOWER(village)) FROM land_parcels) AS villages,
                    (SELECT COUNT(*) FROM documents WHERE is_public = TRUE) AS public_documents,
                    (SELECT COUNT(*) FROM datasets) AS datasets,
                    (SELECT COUNT(*) FROM spatial_layers WHERE is_mock = FALSE) AS spatial_layers_real,
                    (SELECT COUNT(*) FROM indore_climate_observations WHERE is_demo = FALSE) AS climate_observations_real,
                    (SELECT COUNT(*) FROM indore_research_papers WHERE is_demo = FALSE) AS research_papers_real,
                    (SELECT COUNT(*) FROM parcel_ndvi_observations WHERE is_demo = FALSE) AS ndvi_observations_real,
                    (SELECT COUNT(*) FROM parcel_elevation_metrics WHERE is_demo = FALSE) AS elevation_metrics_real,
                    (SELECT COUNT(*) FROM innovation_programs) AS innovation_programs,
                    (SELECT COUNT(*) FROM data_hub_sources WHERE status = 'SYNCED') AS sources_synced
                """
            )
        )
    ).mappings().first()

    return {
        "district": "Indore",
        "is_prototype": True,
        "notice": "Academic prototype — not an official government record.",
        "counts": {k: int(v or 0) for k, v in dict(row).items()},
    }
