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
