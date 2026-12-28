"""Idempotent zero-PII importer for Census 2011 Indore Primary Census Abstract (PCA).

Usage:
    python -m app.scripts.import_census_2011 path/to/census_indore.csv
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Any

import psycopg

from app.scripts.import_court_cases import FORBIDDEN_PII_COLUMNS, PiiColumnError, _norm_col


def _int_or_none(val: Any) -> int | None:
    s = str(val or "").strip().replace(",", "")
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def validate_and_parse_census_csv(path: Path) -> list[dict[str, Any]]:
    """Accepts either village-level PCA or district-level India Census 2011 CSV (Indore filtered)."""
    if not path.exists():
        raise FileNotFoundError(f"Census CSV not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Census CSV is empty or missing header row.")
        norm_map = {_norm_col(h): h for h in reader.fieldnames if h is not None}
        pii_hits = sorted(c for c in norm_map if c in FORBIDDEN_PII_COLUMNS)
        if pii_hits:
            raise PiiColumnError(f"ABORTED — forbidden PII column(s): {', '.join(pii_hits)}")

        rows: list[dict[str, Any]] = []
        for raw in reader:
            dist_name = (raw.get(norm_map.get("district_name", ""), "") or raw.get(norm_map.get("district", ""), "")).strip()
            dist_code = (raw.get(norm_map.get("district_code", ""), "") or "").strip()
            # Filter to Indore (MP State 23, District 439) if multi-district file
            if dist_name and "indore" not in dist_name.lower() and dist_code not in {"439", "0439"}:
                continue

            vname = (
                raw.get(norm_map.get("village_name", ""), "")
                or raw.get(norm_map.get("name", ""), "")
                or raw.get(norm_map.get("area_name", ""), "")
                or dist_name
            ).strip()
            if not vname:
                continue

            vcode = (
                raw.get(norm_map.get("village_code", ""), "")
                or raw.get(norm_map.get("tv_code", ""), "")
                or raw.get(norm_map.get("lgd_code", ""), "")
                or dist_code
                or "439"
            ).strip()
            level = (
                (raw.get(norm_map.get("level", ""), "") or ("DISTRICT" if vcode == dist_code or vname.lower() == "indore" and "village_name" not in norm_map else "VILLAGE"))
                .strip()
                .upper()[:20]
            )
            sub_dist = (
                raw.get(norm_map.get("sub_district", ""), "")
                or raw.get(norm_map.get("tehsil", ""), "")
                or raw.get(norm_map.get("state_name", ""), "")
            ).strip() or None

            hh = _int_or_none(raw.get(norm_map.get("households", "") or norm_map.get("no_hh", "") or norm_map.get("total_households", "")))
            pop = _int_or_none(raw.get(norm_map.get("total_population", "") or norm_map.get("tot_p", "") or norm_map.get("population", "")))
            cult = _int_or_none(raw.get(norm_map.get("cultivators", "") or norm_map.get("main_cl_p", "")))
            agri_lab = _int_or_none(raw.get(norm_map.get("agricultural_labourers", "") or norm_map.get("main_al_p", "") or norm_map.get("agricultural_workers", "")))
            source = (raw.get(norm_map.get("source", ""), "") or "Census of India 2011 PCA (Indore, MP)").strip()[:200]

            rows.append(
                {
                    "state_code": (raw.get(norm_map.get("state_code", ""), "") or "23").strip()[:10],
                    "district_code": (dist_code or "439")[:10],
                    "village_code": vcode[:20],
                    "village_name": vname[:160],
                    "sub_district": sub_dist[:120] if sub_dist else None,
                    "households": hh,
                    "total_population": pop,
                    "cultivators": cult,
                    "agricultural_labourers": agri_lab,
                    "level": level,
                    "source": source,
                }
            )
    return rows


def import_census(csv_path: Path, conn: psycopg.Connection | None = None) -> dict[str, int]:
    rows = validate_and_parse_census_csv(csv_path)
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
                    INSERT INTO census_2011_villages (
                        state_code, district_code, village_code, village_name, sub_district,
                        households, total_population, cultivators, agricultural_labourers, level, source
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (state_code, district_code, village_code, level) DO UPDATE SET
                        village_name = EXCLUDED.village_name,
                        sub_district = EXCLUDED.sub_district,
                        households = EXCLUDED.households,
                        total_population = EXCLUDED.total_population,
                        cultivators = EXCLUDED.cultivators,
                        agricultural_labourers = EXCLUDED.agricultural_labourers,
                        source = EXCLUDED.source
                    """,
                    (
                        r["state_code"],
                        r["district_code"],
                        r["village_code"],
                        r["village_name"],
                        r["sub_district"],
                        r["households"],
                        r["total_population"],
                        r["cultivators"],
                        r["agricultural_labourers"],
                        r["level"],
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
        print("Usage: python -m app.scripts.import_census_2011 <csv_path>")
        sys.exit(2)
    print("Census 2011 import:", import_census(Path(sys.argv[1])))
