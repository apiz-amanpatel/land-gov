from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


def test_bbox_inside_outside_and_invalid() -> None:
    pol = _login("policy@demo.in")
    headers = {"Authorization": f"Bearer {pol}"}

    r_in = client.get("/api/v1/parcels?bbox=75.79,22.63,75.81,22.65", headers=headers)
    assert r_in.status_code == 200
    assert len(r_in.json()["features"]) >= 3

    r_out = client.get("/api/v1/parcels?bbox=70.0,20.0,70.1,20.1", headers=headers)
    assert r_out.status_code == 200
    assert len(r_out.json()["features"]) == 0

    r_bad = client.get("/api/v1/parcels?bbox=75.0,22.0,78.0,25.0", headers=headers)
    assert r_bad.status_code == 422


def test_public_dispute_fields_masked() -> None:
    pub = _login("public@demo.in")
    res = client.get(
        "/api/v1/parcels?bbox=75.79,22.63,75.81,22.65",
        headers={"Authorization": f"Bearer {pub}"},
    )
    assert res.status_code == 200
    for feat in res.json()["features"]:
        props = feat["properties"]
        assert "dispute_flag" not in props
        assert "pending_cases" not in props
        assert "cases" not in props


def test_bowtie_polygon_rejected_422() -> None:
    off = _login("official@demo.in")
    bowtie = {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [75.81, 22.65],
                    [75.812, 22.652],
                    [75.812, 22.65],
                    [75.81, 22.652],
                    [75.81, 22.65],
                ]
            ],
        },
        "properties": {
            "ulpin": "23000000000099",
            "state_code": "MP",
            "district": "Indore",
            "village": "Rau (mock)",
            "survey_number": "999",
            "land_use": "AGRICULTURAL",
            "area_hectares": 1.0,
            "owner_count": 1,
        },
    }
    res = client.post(
        "/api/v1/parcels",
        headers={"Authorization": f"Bearer {off}"},
        json=bowtie,
    )
    assert res.status_code == 422
    assert "self-intersection" in res.json()["detail"].lower()
