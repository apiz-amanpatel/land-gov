"""Idempotent zero-PII importer for India-WRIS / CGWB / MP GWD Indore groundwater metrics.

Usage:
    python -m app.scripts.import_india_wris path/to/indore_groundwater.csv
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Any

import psycopg

from app.scripts.import_court_cases import FORBIDDEN_PII_COLUMNS, PiiColumnError, _norm_col


def _float_or_none(val: Any) -> float | None:
    s = str(val or "").strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _int_or_none(val: Any) -> int | None:
    f = _float_or_none(val)
    return int(round(f)) if f is not None else None


def validate_and_parse_groundwater_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Groundwater CSV not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Groundwater CSV is empty or missing header row.")
        norm_map = {_norm_col(h): h for h in reader.fieldnames if h is not None}
        pii_hits = sorted(c for c in norm_map if c in FORBIDDEN_PII_COLUMNS)
        if pii_hits:
            raise PiiColumnError(f"ABORTED — forbidden PII column(s): {', '.join(pii_hits)}")

        rows: list[dict[str, Any]] = []
        for raw in reader:
            block = (
                raw.get(norm_map.get("block_name", ""), "")
                or raw.get(norm_map.get("block", ""), "")
                or raw.get(norm_map.get("assessment_unit", ""), "")
            ).strip()
            period = (
                raw.get(norm_map.get("assessment_period", ""), "")
                or raw.get(norm_map.get("year", ""), "")
                or "Historical"
            ).strip()
            if not block:
                continue
            rows.append(
                {
                    "district": (raw.get(norm_map.get("district", ""), "") or "Indore").strip()[:80],
                    "block_name": block[:120],
                    "assessment_period": period[:40],
                    "station_count": _int_or_none(raw.get(norm_map.get("station_count", ""))),
                    "mean_water_level_m": _float_or_none(raw.get(norm_map.get("mean_water_level_m", ""))),
                    "min_water_level_m": _float_or_none(raw.get(norm_map.get("min_water_level_m", ""))),
                    "max_water_level_m": _float_or_none(raw.get(norm_map.get("max_water_level_m", ""))),
                    "recharge_ham": _float_or_none(raw.get(norm_map.get("recharge_ham", ""))),
                    "extraction_ham": _float_or_none(raw.get(norm_map.get("extraction_ham", ""))),
                    "stage_of_extraction_pct": _float_or_none(raw.get(norm_map.get("stage_of_extraction_pct", ""))),
                    "category": (raw.get(norm_map.get("category", ""), "") or None),
                    "source": (raw.get(norm_map.get("source", ""), "") or "NWIC / MP Ground Water Dept (Indore)")[:240],
                }
            )
    return rows


def import_groundwater(csv_path: Path, conn: psycopg.Connection | None = None) -> dict[str, int]:
    rows = validate_and_parse_groundwater_csv(csv_path)
    if not rows:
        return {"parsed": 0, "upserted": 0}
    owns = conn is None
    url = os.environ.get("SYNC_DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    active = psycopg.connect(url) if owns else conn
    try:
        with active.cursor() as cur:
            for r in rows:
                cur.execute(
                    """
                    INSERT INTO indore_groundwater_metrics (
                        district, block_name, assessment_period, station_count,
                        mean_water_level_m, min_water_level_m, max_water_level_m,
                        recharge_ham, extraction_ham, stage_of_extraction_pct, category, source
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (district, block_name, assessment_period) DO UPDATE SET
                        station_count = EXCLUDED.station_count,
                        mean_water_level_m = EXCLUDED.mean_water_level_m,
                        min_water_level_m = EXCLUDED.min_water_level_m,
                        max_water_level_m = EXCLUDED.max_water_level_m,
                        recharge_ham = EXCLUDED.recharge_ham,
                        extraction_ham = EXCLUDED.extraction_ham,
                        stage_of_extraction_pct = EXCLUDED.stage_of_extraction_pct,
                        category = EXCLUDED.category,
                        source = EXCLUDED.source,
                        updated_at = now()
                    """,
                    (
                        r["district"],
                        r["block_name"],
                        r["assessment_period"],
                        r["station_count"],
                        r["mean_water_level_m"],
                        r["min_water_level_m"],
                        r["max_water_level_m"],
                        r["recharge_ham"],
                        r["extraction_ham"],
                        r["stage_of_extraction_pct"],
                        r["category"],
                        r["source"],
                    ),
                )
        if owns:
            active.commit()
    finally:
        if owns:
            active.close()
    return {"parsed": len(rows), "upserted": len(rows)}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.scripts.import_india_wris <csv_path>")
        sys.exit(2)
    print("India-WRIS / Groundwater import:", import_groundwater(Path(sys.argv[1])))
