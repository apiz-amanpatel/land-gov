import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_card_and_fields():
    with TestClient(app) as client:
        assert client.get("/api/v1/fields/card").json()["farmland_parcels"] > 100000
        villages = client.get("/api/v1/fields/villages").json()
        if not villages:
            pytest.skip("run app.scripts.load_cadastral first")
        data = client.get("/api/v1/fields", params={"village_code": villages[0]["village_code"]}).json()
        assert data["features"] and "owner" not in str(data["features"][0]["properties"]).lower()
        assert client.get("/api/v1/fields", params={"village_code": "0"}).status_code == 404

        sample = next((f["properties"] for f in data["features"] if f["properties"].get("ulpin")), None)
        assert sample is not None
        ulpin = sample["ulpin"]
        khasra = sample["khasra_no"]
        village = sample["village"]

        # Full real khasra report endpoint (zero PII, disputes masked for public)
        rep = client.get(f"/api/v1/fields/{ulpin}/report")
        assert rep.status_code == 200
        body = rep.json()
        assert body["source_table"] == "cadastral_fields"
        assert body["parcel"]["badge"] == "REAL"
        assert body["disputes"]["cases_masked"] is True
        assert body["disputes"]["mask_reason"] == "hidden for your role"

        # Downloadable PDF report
        pdf = client.get(f"/api/v1/fields/{ulpin}/report.pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF")

        # Know Your Land returns real khasra report when queried
        kyl = client.get("/api/v1/public/know-your-land", params={"village": village, "khasra": khasra})
        assert kyl.status_code == 200
        assert kyl.json()["parcel"]["badge"] == "REAL"
        assert kyl.json()["parcel"]["ulpin"] == ulpin
