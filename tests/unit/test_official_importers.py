"""Unit tests for zero-PII official record importers (IGRMP rates & eCourts/RCCMS cases)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.scripts.import_court_cases import (
    DHI_BASELINE_ULPINS,
    PiiColumnError,
    import_cases,
    validate_and_parse_cases_csv,
)
from app.scripts.import_guideline_rates import (
    import_rates,
    validate_and_parse_rates_csv,
)


def test_guideline_rates_parses_valid_csv_and_normalizes(tmp_path: Path) -> None:
    p = tmp_path / "rates.csv"
    p.write_text(
        "village,land_use,rate_per_sqm_inr,stamp_duty_pct,registration_fee_pct,effective_date,source\n"
        "Rau,agricultural,2100.50,7.5,3.0,2026-04-01,IGRMP Indore FY 2026-27\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_rates_csv(p)
    assert len(rows) == 1
    assert rows[0]["village"] == "Rau"
    assert rows[0]["land_use"] == "AGRICULTURAL"
    assert rows[0]["rate_per_sqm_inr"] == Decimal("2100.50")
    assert rows[0]["effective_date"] == date(2026, 4, 1)


def test_guideline_rates_rejects_pii_and_bad_bounds(tmp_path: Path) -> None:
    pii_csv = tmp_path / "pii_rates.csv"
    pii_csv.write_text(
        "village,land_use,rate_per_sqm_inr,stamp_duty_pct,registration_fee_pct,effective_date,source,owner_name\n"
        "Rau,AGRICULTURAL,1800,7.5,3.0,2026-04-01,IGRMP,Someone\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="forbidden PII"):
        validate_and_parse_rates_csv(pii_csv)

    bad_rate = tmp_path / "bad_rates.csv"
    bad_rate.write_text(
        "village,land_use,rate_per_sqm_inr,stamp_duty_pct,registration_fee_pct,effective_date,source\n"
        "Rau,AGRICULTURAL,-10,7.5,3.0,2026-04-01,IGRMP\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must be > 0"):
        validate_and_parse_rates_csv(bad_rate)


def test_guideline_rates_empty_and_shipped_csv_valid(tmp_path: Path) -> None:
    empty = tmp_path / "empty_rates.csv"
    empty.write_text(
        "village,land_use,rate_per_sqm_inr,stamp_duty_pct,registration_fee_pct,effective_date,source\n",
        encoding="utf-8",
    )
    assert validate_and_parse_rates_csv(empty) == []
    assert import_rates(empty) == {"parsed": 0, "inserted": 0, "updated": 0}

    shipped = Path(__file__).resolve().parents[2] / "backend" / "app" / "field_data" / "igrmp_indore_rates.csv"
    if not shipped.exists():
        shipped = Path("/srv/app/field_data/igrmp_indore_rates.csv")
    rows = validate_and_parse_rates_csv(shipped)
    assert len(rows) >= 27
    assert any(r["village"] == "Rau" and r["land_use"] == "AGRICULTURAL" for r in rows)


@pytest.mark.parametrize(
    "bad_col",
    ["owner_name", "petitioner", "respondent", "party_name", "mobile", "email", "aadhaar"],
)
def test_court_cases_rejects_every_pii_column(tmp_path: Path, bad_col: str) -> None:
    p = tmp_path / f"bad_{bad_col}.csv"
    p.write_text(
        f"ulpin,case_number,court_name,status,filing_date,{bad_col}\n"
        "80L8LPD8P4HCH0,RCCMS/2026/01,SDM Rau,PENDING,2026-02-01,REDACTED\n",
        encoding="utf-8",
    )
    with pytest.raises(PiiColumnError, match=bad_col):
        validate_and_parse_cases_csv(p)


def test_court_cases_parses_anonymized_csv_and_protects_dhi_baseline(tmp_path: Path) -> None:
    p = tmp_path / "cases.csv"
    p.write_text(
        "ulpin,case_number,court_name,status,filing_date,outcome,source\n"
        "80L8LPD8P4HCH0,RCCMS/2026/99,SDM Rau,pending,2026-01-15,,MP RCCMS\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_cases_csv(p)
    assert len(rows) == 1
    assert rows[0]["status"] == "PENDING"
    assert rows[0]["filing_date"] == date(2026, 1, 15)
    assert rows[0]["source"] == "MP RCCMS"

    # Baseline DHI = 1.898 parcels must be skipped when targeting land_parcels
    assert {"23000000000001", "23000000000002", "23000000000003"} == DHI_BASELINE_ULPINS

    class _FakeCursor:
        def __init__(self) -> None:
            self.executed: list[tuple[str, tuple]] = []

        def __enter__(self) -> "_FakeCursor":
            return self

        def __exit__(self, *args) -> None:
            return None

        def execute(self, sql: str, params: tuple = ()) -> None:
            self.executed.append((sql, params))

        def executemany(self, sql: str, seq_of_params) -> None:
            for params in seq_of_params:
                self.executed.append((sql, params))

        def fetchone(self):
            return None

    class _FakeConn:
        def cursor(self) -> _FakeCursor:
            return _FakeCursor()

    base_csv = tmp_path / "base.csv"
    base_csv.write_text(
        "ulpin,case_number,court_name,status,filing_date\n"
        "23000000000001,MOCK/BASE/1,SDM Rau,PENDING,2026-01-15\n",
        encoding="utf-8",
    )
    res = import_cases(base_csv, target="both", conn=_FakeConn())  # type: ignore[arg-type]
    assert res["skipped_baseline"] == 1
    assert res["land_upserted"] == 0
