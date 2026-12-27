"""Integration tests for Phase F Self-Service Analysis Tools."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "policy@demo.in") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_csv_profile_correlate_group_and_save() -> None:
    headers = _login()
    csv_bytes = b"village,area,cost\nRau,1.0,100\nRau,2.0,200\nBijalpura,3.0,300\nMhow,4.0,400\n"
    prof = client.post(
        "/api/v1/analysis-tools/profile",
        headers=headers,
        files={"file": ("indore_test.csv", csv_bytes, "text/csv")},
    )
    assert prof.status_code == 200, prof.text
    body = prof.json()
    assert body["profile"]["row_count"] == 4
    assert "causation" in body["causation_warning"].lower()

    corr = client.post(
        "/api/v1/analysis-tools/correlate",
        headers=headers,
        json={"rows": body["sample_rows"], "x_col": "area", "y_col": "cost"},
    )
    assert corr.status_code == 200
    cbody = corr.json()
    assert cbody["sample_size_n"] == 4
    assert cbody["pearson_r"] == 1.0
    assert "causation" in cbody["warning"].lower()

    grp = client.post(
        "/api/v1/analysis-tools/group",
        headers=headers,
        json={"rows": body["sample_rows"], "group_by": "village", "metric_col": "cost", "agg": "sum"},
    )
    assert grp.status_code == 200
    assert grp.json()["groups"][0]["group"] == "Mhow"

    saved = client.post(
        "/api/v1/analysis-tools/save",
        headers=headers,
        json={
            "name": "Phase F Test Analysis",
            "source_filename": "indore_test.csv",
            "file_format": "CSV",
            "profile": body["profile"],
            "summary_result": {"correlation": cbody},
        },
    )
    assert saved.status_code == 201, saved.text


def test_geojson_profile_extracts_bbox() -> None:
    headers = _login()
    gj = b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"village":"Rau","score":1.5},"geometry":{"type":"Point","coordinates":[75.8,22.6]}},{"type":"Feature","properties":{"village":"Mhow","score":2.5},"geometry":{"type":"Point","coordinates":[75.9,22.7]}}]}'
    prof = client.post(
        "/api/v1/analysis-tools/profile",
        headers=headers,
        files={"file": ("pts.geojson", gj, "application/json")},
    )
    assert prof.status_code == 200
    assert prof.json()["profile"]["bbox"] == [75.8, 22.6, 75.9, 22.7]
