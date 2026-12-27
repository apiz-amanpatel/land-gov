"""Unit tests for Phase 7 API key helpers, scopes, bbox parsing, rate limiting, and masking."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.platform_apis import (
    ApiKeyCreate,
    _check_and_increment_api_key_rate_limit,
    _hash_api_key,
    _parse_bbox,
    _serialize_parcel_feature,
)


def test_api_key_hashing_is_deterministic_sha256() -> None:
    h1 = _hash_api_key("lg_live_testsecret")
    h2 = _hash_api_key("lg_live_testsecret")
    h3 = _hash_api_key("lg_live_other")
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3


def test_api_key_scope_validation() -> None:
    valid = ApiKeyCreate(name="QGIS Reader", scopes=["read:ogc", "read:ogc"])
    assert valid.scopes == ["read:ogc"]

    with pytest.raises(ValidationError):
        ApiKeyCreate(name="Bad Scope", scopes=["admin:all"])

    with pytest.raises(ValidationError):
        ApiKeyCreate(name="Empty Scope", scopes=[])


def test_parse_bbox_valid_and_invalid() -> None:
    assert _parse_bbox(None) is None
    assert _parse_bbox("75.7,22.6,75.9,22.8") == (75.7, 22.6, 75.9, 22.8)

    with pytest.raises(HTTPException) as exc1:
        _parse_bbox("75.7,22.6,75.9")
    assert exc1.value.status_code == 400

    with pytest.raises(HTTPException) as exc2:
        _parse_bbox("75.9,22.6,75.7,22.8")
    assert exc2.value.status_code == 400


def test_serialize_parcel_feature_masks_disputes() -> None:
    row = {
        "ulpin": "23000000000001",
        "village": "Rau",
        "khasra_number": "101/1",
        "land_use": "AGRICULTURAL",
        "area_hectares": 1.5,
        "cadastral_verified": True,
        "is_demo": True,
        "geom_json": '{"type":"Polygon","coordinates":[[[75.8,22.6],[75.81,22.6],[75.81,22.61],[75.8,22.61],[75.8,22.6]]]}',
        "pending_cases": 2,
    }

    masked = _serialize_parcel_feature(row, masked=True)
    assert masked["properties"]["cases_masked"] is True
    assert masked["properties"]["mask_reason"] == "hidden for your role"
    assert "pending_cases" not in masked["properties"]
    assert masked["properties"]["badge"] == "DEMO"

    visible = _serialize_parcel_feature(row, masked=False)
    assert visible["properties"]["cases_masked"] is False
    assert visible["properties"]["pending_cases"] == 2

    unknown_row = {**row, "ulpin": "UNKN-12345", "is_demo": False}
    unk = _serialize_parcel_feature(unknown_row, masked=True)
    assert unk["properties"]["ulpin"] == ""
    assert unk["properties"]["badge"] == "REAL"


def test_redis_rate_limit_enforces_cap_and_degrades_gracefully() -> None:
    counter = {"val": 0}

    class FakePipe:
        def incr(self, _key: str) -> None:
            counter["val"] += 1

        def expire(self, _key: str, _ttl: int) -> None:
            return None

        def execute(self) -> tuple[int, bool]:
            return counter["val"], True

    fake_redis = SimpleNamespace(pipeline=lambda: FakePipe())
    with patch("app.api.platform_apis._get_redis_client", return_value=fake_redis):
        allowed1, rem1, retry1 = _check_and_increment_api_key_rate_limit("kid-1", 2)
        allowed2, rem2, retry2 = _check_and_increment_api_key_rate_limit("kid-1", 2)
        allowed3, rem3, retry3 = _check_and_increment_api_key_rate_limit("kid-1", 2)

    assert (allowed1, rem1, retry1) == (True, 1, 0)
    assert (allowed2, rem2, retry2) == (True, 0, 0)
    assert allowed3 is False
    assert rem3 == 0
    assert retry3 >= 1

    with patch("app.api.platform_apis._get_redis_client", return_value=None):
        allowed, rem, retry = _check_and_increment_api_key_rate_limit("kid-1", 5)
    assert (allowed, rem, retry) == (True, 5, 0)
