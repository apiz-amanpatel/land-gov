import pytest

from app.services.dhi import DISCLAIMER, compute_dhi

SAMPLE_PARCELS = [
    {
        "ulpin": "23000000000001",
        "area_hectares": 1.5,
        "pending_cases": 2,
        "cadastral_verified": True,
        "owner_count": 4,
    },
    {
        "ulpin": "23000000000002",
        "area_hectares": 1.0,
        "pending_cases": 0,
        "cadastral_verified": False,
        "owner_count": 2,
    },
    {
        "ulpin": "23000000000003",
        "area_hectares": 2.0,
        "pending_cases": 1,
        "cadastral_verified": True,
        "owner_count": 1,
    },
]


def test_dhi_worked_example() -> None:
    res = compute_dhi(SAMPLE_PARCELS)
    assert res["total"] == 1.898
    assert res["mean_per_parcel"] == 0.633
    assert res["disclaimer"] == DISCLAIMER

    scores = {p["ulpin"]: p["score"] for p in res["parcels"]}
    assert scores["23000000000001"] == 0.989
    assert scores["23000000000002"] == 0.520
    assert scores["23000000000003"] == 0.389


def test_dhi_weights_must_sum_to_one() -> None:
    with pytest.raises(ValueError):
        compute_dhi(SAMPLE_PARCELS, weights={"w1": 0.5, "w2": 0.5, "w3": 0.5})


def test_dhi_weights_must_be_non_negative() -> None:
    with pytest.raises(ValueError):
        compute_dhi(SAMPLE_PARCELS, weights={"w1": -0.1, "w2": 0.6, "w3": 0.5})
