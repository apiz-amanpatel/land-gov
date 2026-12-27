"""Anonymized CLI importer for eCourts / MP RCCMS land cases (Zero PII).

Strictly aborts if any forbidden PII column header is present.
Loads anonymized rows into `field_court_cases` (and optionally `court_cases` for matching
non-baseline `land_parcels` while leaving DHI = 1.898 baseline parcels A, B, C untouched).

Usage:
    python -m app.scripts.import_court_cases path/to/cases.csv
    python -m app.scripts.import_court_cases path/to/cases.csv --target both
"""

from __future__ import annotations

import csv
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

import psycopg

REQUIRED_COLUMNS = ("ulpin", "case_number", "court_name", "status", "filing_date")
ALLOWED_STATUSES = {"PENDING", "DISPOSED", "CLOSED", "STAYED", "UNKNOWN"}
DHI_BASELINE_ULPINS = {"23000000000001", "23000000000002", "23000000000003"}

FORBIDDEN_PII_COLUMNS = {
    "owner_name",
    "petitioner",
    "respondent",
    "party_name",
    "mobile",
    "email",
    "aadhaar",
    "aadhar",
    "father_name",
    "phone",
    "pan",
    "owner",
    "applicant_name",
    "parties",
}


class PiiColumnError(ValueError):
    """Raised when an input CSV contains forbidden personally identifiable columns."""


def _norm_col(name: str) -> str:
    return name.strip().lstrip("\ufeff").lower().replace("-", "_").replace(" ", "_")


def validate_and_parse_cases_csv(path: Path) -> list[dict[str, Any]]:
    """Validate headers against PII guard and parse anonymized case rows."""
    if not path.exists():
        raise FileNotFoundError(f"Court cases CSV not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV file is empty or missing header row.")

        norm_map = {_norm_col(h): h for h in reader.fieldnames if h is not None}
        pii_hits = sorted(c for c in norm_map if c in FORBIDDEN_PII_COLUMNS)
        if pii_hits:
            raise PiiColumnError(
                f"ABORTED — forbidden PII column(s) found in CSV header: {', '.join(pii_hits)}. "
                "Strip all names, contact details, and ID numbers before importing."
            )

        missing = [c for c in REQUIRED_COLUMNS if c not in norm_map]
        if missing:
            raise ValueError(f"Missing required column(s): {', '.join(missing)}")

        parsed: list[dict[str, Any]] = []
        for row_num, raw in enumerate(reader, start=2):
            ulpin = (raw.get(norm_map["ulpin"]) or "").strip()
            case_no = (raw.get(norm_map["case_number"]) or "").strip()
            court = (raw.get(norm_map["court_name"]) or "").strip()
            status = (raw.get(norm_map["status"]) or "").strip().upper()
            filing_raw = (raw.get(norm_map["filing_date"]) or "").strip()
            outcome = (raw.get(norm_map["outcome"]) or "").strip() if "outcome" in norm_map else ""
            source = (raw.get(norm_map["source"]) or "").strip() if "source" in norm_map else ""

            if not ulpin or not case_no or not court or not status:
                raise ValueError(f"Row {row_num}: ulpin, case_number, court_name, and status are required.")
            if status not in ALLOWED_STATUSES:
                raise ValueError(f"Row {row_num}: invalid status '{status}'. Allowed: {sorted(ALLOWED_STATUSES)}")

            filing_date: date | None = None
            if filing_raw:
                try:
                    filing_date = date.fromisoformat(filing_raw[:10])
                except ValueError as exc:
                    raise ValueError(f"Row {row_num}: invalid ISO filing_date '{filing_raw}'.") from exc

            parsed.append(
                {
                    "ulpin": ulpin[:20],
                    "case_number": case_no[:80],
                    "court_name": court[:150],
                    "status": status[:20],
                    "filing_date": filing_date,
                    "outcome": outcome[:120] or None,
                    "source": (source or "eCourts / MP RCCMS (anonymized CSV)")[:200],
                }
            )
    return parsed


def _connect() -> psycopg.Connection:
    url = os.environ["SYNC_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    return psycopg.connect(url)


def import_cases(
    csv_path: Path,
    target: str = "field",
    conn: psycopg.Connection | None = None,
) -> dict[str, int]:
    """Import anonymized court cases into `field_court_cases` (and optionally `court_cases`)."""
    if target not in {"field", "land", "both"}:
        raise ValueError("target must be one of: field, land, both")

    rows = validate_and_parse_cases_csv(csv_path)
    if not rows:
        return {"parsed": 0, "field_upserted": 0, "land_upserted": 0, "skipped_baseline": 0}

    field_upserted = 0
    land_upserted = 0
    skipped_baseline = 0
    owns_conn = conn is None
    active_conn = _connect() if owns_conn else conn
    try:
        with active_conn.cursor() as cur:
            for r in rows:
                if target in {"field", "both"}:
                    cur.execute(
                        """
                        INSERT INTO field_court_cases (
                            case_number, court_name, ulpin, status, filing_date, outcome, source
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (case_number, court_name, ulpin) DO UPDATE SET
                            status = EXCLUDED.status,
                            filing_date = EXCLUDED.filing_date,
                            outcome = EXCLUDED.outcome,
                            source = EXCLUDED.source
                        """,
                        (
                            r["case_number"],
                            r["court_name"],
                            r["ulpin"],
                            r["status"],
                            r["filing_date"],
                            r["outcome"],
                            r["source"],
                        ),
                    )
                    field_upserted += 1

                if target in {"land", "both"}:
                    if r["ulpin"] in DHI_BASELINE_ULPINS:
                        skipped_baseline += 1
                        continue
                    if r["status"] not in {"PENDING", "DISPOSED"} or r["filing_date"] is None:
                        continue
                    cur.execute(
                        "SELECT parcel_id FROM land_parcels WHERE ulpin = %s",
                        (r["ulpin"],),
                    )
                    match = cur.fetchone()
                    if not match:
                        continue
                    cur.execute(
                        """
                        INSERT INTO court_cases (parcel_id, case_number, court_name, status, filing_date)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (case_number) DO UPDATE SET
                            court_name = EXCLUDED.court_name,
                            status = EXCLUDED.status,
                            filing_date = EXCLUDED.filing_date
                        """,
                        (match[0], r["case_number"][:60], r["court_name"], r["status"], r["filing_date"]),
                    )
                    land_upserted += 1
        if owns_conn:
            active_conn.commit()
    finally:
        if owns_conn:
            active_conn.close()

    return {
        "parsed": len(rows),
        "field_upserted": field_upserted,
        "land_upserted": land_upserted,
        "skipped_baseline": skipped_baseline,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.scripts.import_court_cases <csv_path> [--target field|land|both]")
        sys.exit(2)
    path_arg = Path(sys.argv[1])
    target_arg = "field"
    if "--target" in sys.argv:
        target_arg = sys.argv[sys.argv.index("--target") + 1]
    stats = import_cases(path_arg, target=target_arg)
    print(f"Court cases import complete: {stats}")
