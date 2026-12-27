"""Idempotent CLI importer for official Indore Collector Guideline Rates (IGRMP).

Zero PII: only accepts village, land use, rate, duty percentages, effective date, and source.
Inserts/updates rows in `guideline_rates` with `is_demo = FALSE` so the calculator always
prefers official rates over indicative `is_demo = TRUE` fallback rows.

Usage:
    python -m app.scripts.import_guideline_rates
    python -m app.scripts.import_guideline_rates /path/to/igrmp_indore_rates.csv
"""

from __future__ import annotations

import csv
import os
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import psycopg

DEFAULT_CSV = Path(__file__).resolve().parents[1] / "field_data" / "igrmp_indore_rates.csv"

REQUIRED_COLUMNS = (
    "village",
    "land_use",
    "rate_per_sqm_inr",
    "stamp_duty_pct",
    "registration_fee_pct",
    "effective_date",
    "source",
)

FORBIDDEN_PII_COLUMNS = {
    "owner_name",
    "owner",
    "father_name",
    "petitioner",
    "respondent",
    "party_name",
    "mobile",
    "phone",
    "email",
    "aadhaar",
    "aadhar",
    "pan",
}


def _norm_col(name: str) -> str:
    return name.strip().lstrip("\ufeff").lower().replace("-", "_").replace(" ", "_")


def validate_and_parse_rates_csv(path: Path) -> list[dict[str, Any]]:
    """Validate CSV headers (no PII, required columns present) and parse rows strictly."""
    if not path.exists():
        raise FileNotFoundError(f"Guideline rates CSV not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV file is empty or missing header row.")

        norm_map = {_norm_col(h): h for h in reader.fieldnames if h is not None}
        pii_hits = sorted(c for c in norm_map if c in FORBIDDEN_PII_COLUMNS)
        if pii_hits:
            raise ValueError(f"Aborted: forbidden PII column(s) detected: {', '.join(pii_hits)}")

        missing = [c for c in REQUIRED_COLUMNS if c not in norm_map]
        if missing:
            raise ValueError(f"Missing required column(s): {', '.join(missing)}")

        parsed: list[dict[str, Any]] = []
        for row_num, raw in enumerate(reader, start=2):
            village = (raw.get(norm_map["village"]) or "").strip()
            land_use = (raw.get(norm_map["land_use"]) or "").strip().upper()
            source = (raw.get(norm_map["source"]) or "").strip()
            eff_raw = (raw.get(norm_map["effective_date"]) or "").strip()
            if not village or not land_use or not source or not eff_raw:
                raise ValueError(f"Row {row_num}: village, land_use, effective_date, and source are required.")

            try:
                eff_date = date.fromisoformat(eff_raw[:10])
            except ValueError as exc:
                raise ValueError(f"Row {row_num}: invalid ISO effective_date '{eff_raw}'.") from exc

            try:
                rate = Decimal((raw.get(norm_map["rate_per_sqm_inr"]) or "").strip())
                stamp_pct = Decimal((raw.get(norm_map["stamp_duty_pct"]) or "").strip())
                reg_pct = Decimal((raw.get(norm_map["registration_fee_pct"]) or "").strip())
            except InvalidOperation as exc:
                raise ValueError(f"Row {row_num}: rate/duty values must be numeric.") from exc

            if rate <= 0:
                raise ValueError(f"Row {row_num}: rate_per_sqm_inr must be > 0.")
            if not (Decimal(0) <= stamp_pct <= Decimal(30)):
                raise ValueError(f"Row {row_num}: stamp_duty_pct must be between 0 and 30.")
            if not (Decimal(0) <= reg_pct <= Decimal(15)):
                raise ValueError(f"Row {row_num}: registration_fee_pct must be between 0 and 15.")

            parsed.append(
                {
                    "village": village[:120],
                    "land_use": land_use[:40],
                    "rate_per_sqm_inr": rate,
                    "stamp_duty_pct": stamp_pct,
                    "registration_fee_pct": reg_pct,
                    "effective_date": eff_date,
                    "source": source[:200],
                }
            )
    return parsed


def _connect() -> psycopg.Connection:
    url = os.environ["SYNC_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    return psycopg.connect(url)


def import_rates(csv_path: Path = DEFAULT_CSV, conn: psycopg.Connection | None = None) -> dict[str, int]:
    """Upsert official Indore guideline rates with is_demo = FALSE (idempotent)."""
    rows = validate_and_parse_rates_csv(csv_path)
    if not rows:
        return {"parsed": 0, "inserted": 0, "updated": 0}

    inserted = 0
    updated = 0
    owns_conn = conn is None
    active_conn = _connect() if owns_conn else conn
    try:
        with active_conn.cursor() as cur:
            for r in rows:
                cur.execute(
                    """
                    SELECT rate_id
                    FROM guideline_rates
                    WHERE LOWER(village) = LOWER(%s)
                      AND UPPER(land_use) = UPPER(%s)
                      AND effective_date = %s
                      AND is_demo = FALSE
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (r["village"], r["land_use"], r["effective_date"]),
                )
                existing = cur.fetchone()
                if existing:
                    cur.execute(
                        """
                        UPDATE guideline_rates
                        SET rate_per_sqm_inr = %s,
                            stamp_duty_pct = %s,
                            registration_fee_pct = %s,
                            source = %s
                        WHERE rate_id = %s
                        """,
                        (
                            r["rate_per_sqm_inr"],
                            r["stamp_duty_pct"],
                            r["registration_fee_pct"],
                            r["source"],
                            existing[0],
                        ),
                    )
                    updated += 1
                else:
                    cur.execute(
                        """
                        INSERT INTO guideline_rates (
                            village, land_use, rate_per_sqm_inr,
                            stamp_duty_pct, registration_fee_pct,
                            effective_date, source, is_demo
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, FALSE)
                        """,
                        (
                            r["village"],
                            r["land_use"],
                            r["rate_per_sqm_inr"],
                            r["stamp_duty_pct"],
                            r["registration_fee_pct"],
                            r["effective_date"],
                            r["source"],
                        ),
                    )
                    inserted += 1
        if owns_conn:
            active_conn.commit()
    finally:
        if owns_conn:
            active_conn.close()

    return {"parsed": len(rows), "inserted": inserted, "updated": updated}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    stats = import_rates(target)
    print(f"Guideline rates import complete: {stats}")
