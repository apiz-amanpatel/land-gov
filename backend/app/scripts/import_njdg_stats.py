"""Idempotent zero-PII importer for NJDG aggregate Indore judicial pendency counts.

Usage:
    python -m app.scripts.import_njdg_stats path/to/njdg_indore_summary.csv
"""

from __future__ import annotations

import csv
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

import psycopg

from app.scripts.import_court_cases import FORBIDDEN_PII_COLUMNS, PiiColumnError, _norm_col

REQUIRED_COLS = ("court_type", "case_category", "age_bucket", "pending_count", "capture_date", "source_url")


def validate_and_parse_njdg_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"NJDG CSV not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("NJDG CSV is empty or missing header row.")
        norm_map = {_norm_col(h): h for h in reader.fieldnames if h is not None}
        pii_hits = sorted(c for c in norm_map if c in FORBIDDEN_PII_COLUMNS)
        if pii_hits:
            raise PiiColumnError(f"ABORTED — forbidden PII column(s): {', '.join(pii_hits)}")
        missing = [c for c in REQUIRED_COLS if c not in norm_map]
        if missing:
            raise ValueError(f"Missing required column(s): {', '.join(missing)}")

        rows: list[dict[str, Any]] = []
        for idx, raw in enumerate(reader, start=2):
            cnt = int(str(raw.get(norm_map["pending_count"]) or "0").strip().replace(",", ""))
            if cnt < 0:
                raise ValueError(f"Row {idx}: pending_count must be >= 0.")
            cap_date = date.fromisoformat(str(raw.get(norm_map["capture_date"]) or "").strip()[:10])
            rows.append(
                {
                    "district": (raw.get(norm_map.get("district", ""), "") or "Indore").strip()[:80],
                    "court_type": str(raw.get(norm_map["court_type"])).strip()[:80],
                    "case_category": str(raw.get(norm_map["case_category"])).strip()[:80],
                    "age_bucket": str(raw.get(norm_map["age_bucket"])).strip()[:60],
                    "pending_count": cnt,
                    "capture_date": cap_date,
                    "source_url": str(raw.get(norm_map["source_url"])).strip(),
                }
            )
    return rows


def import_njdg(csv_path: Path, conn: psycopg.Connection | None = None) -> dict[str, int]:
    rows = validate_and_parse_njdg_csv(csv_path)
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
                    INSERT INTO judicial_pendency_stats (
                        district, court_type, case_category, age_bucket,
                        pending_count, capture_date, source_url
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (district, court_type, case_category, age_bucket, capture_date) DO UPDATE SET
                        pending_count = EXCLUDED.pending_count,
                        source_url = EXCLUDED.source_url
                    """,
                    (
                        r["district"],
                        r["court_type"],
                        r["case_category"],
                        r["age_bucket"],
                        r["pending_count"],
                        r["capture_date"],
                        r["source_url"],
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
        print("Usage: python -m app.scripts.import_njdg_stats <csv_path>")
        sys.exit(2)
    print("NJDG import:", import_njdg(Path(sys.argv[1])))
