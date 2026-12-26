from app.services.diversion import DISCLAIMER, compute_diversion

SAMPLE_PARCELS = [
    {
        "ulpin": "23000000000001",
        "ndvi_degradation": 0.20,
        "dist_infra_km": 2.0,
        "circle_rate_var_pct": 25.0,
        "canal_irrigation": 0.4,
    },
    {
        "ulpin": "23000000000002",
        "ndvi_degradation": 0.10,
        "dist_infra_km": 4.0,
        "circle_rate_var_pct": 10.0,
        "canal_irrigation": 0.8,
    },
    {
        "ulpin": "23000000000003",
        "ndvi_degradation": 0.05,
        "dist_infra_km": 6.0,
        "circle_rate_var_pct": 5.0,
        "canal_irrigation": 0.9,
    },
]


def test_diversion_worked_example() -> None:
    res = compute_diversion(SAMPLE_PARCELS)
    assert res["disclaimer"] == DISCLAIMER
    probs = {p["ulpin"]: p["probability"] for p in res["parcels"]}
    assert probs["23000000000001"] == 0.3775
    assert probs["23000000000002"] == 0.0998
    assert probs["23000000000003"] == 0.0592


def test_diversion_zero_and_large_distance_boundaries() -> None:
    res = compute_diversion(
        [
            {
                "ulpin": "23000000000010",
                "ndvi_degradation": 0.1,
                "dist_infra_km": 0.0,
                "circle_rate_var_pct": 10.0,
                "canal_irrigation": 0.5,
            },
            {
                "ulpin": "23000000000011",
                "ndvi_degradation": 0.1,
                "dist_infra_km": 100000.0,
                "circle_rate_var_pct": 10.0,
                "canal_irrigation": 0.5,
            },
        ]
    )
    zero_dist = res["parcels"][0]
    large_dist = res["parcels"][1]
    assert zero_dist["terms"]["proximity"] == 20.0
    assert 0.0 < zero_dist["probability"] <= 1.0
    assert large_dist["terms"]["proximity"] < 0.001


def test_diversion_missing_input_flagged() -> None:
    res = compute_diversion(
        [
            {
                "ulpin": "23000000000012",
                "ndvi_degradation": None,
                "dist_infra_km": 2.0,
                "circle_rate_var_pct": 10.0,
                "canal_irrigation": 0.5,
            }
        ]
    )
    p = res["parcels"][0]
    assert p["status"] == "missing_data"
    assert p["probability"] is None
    assert "ndvi_degradation" in p["missing_fields"]
