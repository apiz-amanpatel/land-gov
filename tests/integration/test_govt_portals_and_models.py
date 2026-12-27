"""Integration tests for expanded government portals and model governance cards."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "public@demo.in") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_models_cards_endpoint_returns_cards() -> None:
    resp = client.get("/api/v1/models/cards", headers=_login())
    assert resp.status_code == 200
    body = resp.json()
    assert body["district"] == "Indore"
    assert "deterministic_baselines" in body
    assert isinstance(body["cards"], list)


def test_data_hub_includes_expanded_govt_portals() -> None:
    resp = client.get("/api/v1/data-hub/sources", headers=_login())
    assert resp.status_code == 200
    keys = {s["source_key"] for s in resp.json()["sources"]}
    expected = {
        "survey_of_india",
        "parivesh_moefcc",
        "india_wris_cgwb",
        "lgd_india",
        "mp_igr_sampada",
        "mp_rccms",
        "njdg_ecourts",
    }
    assert expected.issubset(keys)
