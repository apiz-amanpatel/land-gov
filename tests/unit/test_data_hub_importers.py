"""Unit tests for Phase 9 Data Hub zero-PII importers, templates & upload endpoint guards."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.scripts.import_census_2011 import validate_and_parse_census_csv
from app.scripts.import_court_cases import PiiColumnError, validate_and_parse_cases_csv
from app.scripts.import_india_wris import validate_and_parse_groundwater_csv
from app.scripts.import_njdg_stats import validate_and_parse_njdg_csv
from app.scripts.import_survey_of_india import extract_indore_features


def test_census_parser_filters_indore_and_rejects_pii(tmp_path: Path) -> None:
    p = tmp_path / "census.csv"
    p.write_text(
        "State name,District name,District code,Households,Population,Cultivators,Agricultural_Workers\n"
        "MADHYA PRADESH,Indore,439,650000,3276697,100000,80000\n"
        "MADHYA PRADESH,Bhopal,444,500000,2371061,50000,30000\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_census_csv(p)
    assert len(rows) == 1
    assert rows[0]["district_code"] == "439"
    assert rows[0]["total_population"] == 3276697

    bad = tmp_path / "census_pii.csv"
    bad.write_text("district_name,owner_name,households\nIndore,Secret,10\n", encoding="utf-8")
    with pytest.raises(PiiColumnError):
        validate_and_parse_census_csv(bad)


def test_groundwater_parser_and_pii_guard(tmp_path: Path) -> None:
    p = tmp_path / "gw.csv"
    p.write_text(
        "district,block_name,assessment_period,station_count,mean_water_level_m\n"
        "Indore,Sanwer,1974-2025,22,11.45\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_groundwater_csv(p)
    assert len(rows) == 1
    assert rows[0]["block_name"] == "Sanwer"
    assert rows[0]["mean_water_level_m"] == 11.45

    bad = tmp_path / "gw_pii.csv"
    bad.write_text("block_name,mobile\nSanwer,9999999999\n", encoding="utf-8")
    with pytest.raises(PiiColumnError):
        validate_and_parse_groundwater_csv(bad)


def test_njdg_parser_and_pii_guard(tmp_path: Path) -> None:
    p = tmp_path / "njdg.csv"
    p.write_text(
        "district,court_type,case_category,age_bucket,pending_count,capture_date,source_url\n"
        "Indore,District Court,Civil,0-1 years,1200,2026-12-28,https://njdg.ecourts.gov.in/\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_njdg_csv(p)
    assert len(rows) == 1
    assert rows[0]["pending_count"] == 1200

    bad = tmp_path / "njdg_pii.csv"
    bad.write_text(
        "court_type,case_category,age_bucket,pending_count,capture_date,source_url,party_name\n"
        "District Court,Civil,0-1 years,10,2026-12-28,https://njdg.ecourts.gov.in/,REDACTED\n",
        encoding="utf-8",
    )
    with pytest.raises(PiiColumnError):
        validate_and_parse_njdg_csv(bad)


def test_soi_extracts_indore_only(tmp_path: Path) -> None:
    p = tmp_path / "soi.geojson"
    p.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"DISTRICT": "INDORE", "VILLAGE": "Rau"},
                        "geometry": {"type": "Polygon", "coordinates": [[[75.8, 22.6], [75.81, 22.6], [75.81, 22.61], [75.8, 22.6]]]},
                    },
                    {
                        "type": "Feature",
                        "properties": {"DISTRICT": "BHOPAL", "VILLAGE": "Berasia"},
                        "geometry": {"type": "Polygon", "coordinates": [[[77.4, 23.2], [77.41, 23.2], [77.41, 23.21], [77.4, 23.2]]]},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    feats = extract_indore_features(p)
    assert len(feats) == 1
    assert feats[0]["name"] == "Rau"


def test_data_hub_template_and_upload_guards() -> None:
    with TestClient(app) as client:
        tpl = client.get("/api/v1/data-hub/sources/ecourts/template")
        assert tpl.status_code == 200
        assert "ulpin,case_number" in tpl.text

        # Public role blocked from uploading
        pub_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "public@demo.in", "password": "Demo@12345"},
        ).json()["access_token"]
        r_pub = client.post(
            "/api/v1/data-hub/sources/ecourts/upload",
            headers={"Authorization": f"Bearer {pub_tok}"},
            files={"file": ("cases.csv", b"ulpin,case_number\n", "text/csv")},
        )
        assert r_pub.status_code == 403

        # Researcher upload containing forbidden PII column must fail with 422
        res_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "researcher@demo.in", "password": "Demo@12345"},
        ).json()["access_token"]
        r_pii = client.post(
            "/api/v1/data-hub/sources/ecourts/upload",
            headers={"Authorization": f"Bearer {res_tok}"},
            files={
                "file": (
                    "bad.csv",
                    b"ulpin,case_number,court_name,status,filing_date,petitioner\n80L8LPD8P4HCH0,C1,SDM,PENDING,2026-01-01,REDACTED\n",
                    "text/csv",
                )
            },
        )
        assert r_pii.status_code == 422
        assert "petitioner" in r_pii.json()["detail"].lower()


def test_court_cases_nullable_ulpin_dedup_and_pii_guard(tmp_path: Path) -> None:
    p = tmp_path / "district_cases.csv"
    p.write_text(
        "ulpin,case_number,court_name,status,filing_date,outcome,source\n"
        ",RCS A/1/2025,\"District Court, Indore\",PENDING,,Initial,eCourts India\n"
        "ECOURTS-INDORE-DC,RCS A/1/2025,\"District Court, Indore\",PENDING,2024-12-24,Hearing,eCourts India\n"
        "80L8LPD8P4HCH0,0001/A-6/2026-27,Tehsildar Rau,PENDING,2026-01-10,Mutation,MP RCCMS\n",
        encoding="utf-8",
    )
    rows = validate_and_parse_cases_csv(p)
    assert len(rows) == 2
    by_case = {r["case_number"]: r for r in rows}
    assert by_case["RCS A/1/2025"]["ulpin"] is None
    assert by_case["RCS A/1/2025"]["filing_date"].isoformat() == "2024-12-24"
    assert by_case["RCS A/1/2025"]["outcome"] == "Hearing"
    assert by_case["0001/A-6/2026-27"]["ulpin"] == "80L8LPD8P4HCH0"

    bad = tmp_path / "bad_adv.csv"
    bad.write_text(
        "ulpin,case_number,court_name,status,filing_date,advocate_name\n"
        ",RCS A/2/2025,DC Indore,PENDING,2025-01-01,REDACTED\n",
        encoding="utf-8",
    )
    with pytest.raises(PiiColumnError):
        validate_and_parse_cases_csv(bad)
