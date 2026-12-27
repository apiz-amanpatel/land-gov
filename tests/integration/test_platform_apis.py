"""Integration tests for Phase 7 Scoped API Keys, OGC Features, Admin Approvals & Masked GeoJSON Export."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str = "Demo@12345") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_ogc_collections_and_masked_export_requires_auth() -> None:
    assert client.get("/api/v1/ogc/collections").status_code == 401
    assert client.get("/api/v1/exports/parcels.geojson").status_code == 401


def test_ogc_collections_and_masked_export_for_public() -> None:
    headers = _login("public@demo.in")
    cols = client.get("/api/v1/ogc/collections", headers=headers)
    assert cols.status_code == 200
    assert any(c["id"] == "indore_parcels" for c in cols.json()["collections"])

    exp = client.get("/api/v1/exports/parcels.geojson?limit=10", headers=headers)
    assert exp.status_code == 200
    body = exp.json()
    assert body["type"] == "FeatureCollection"
    for feat in body["features"]:
        assert feat["properties"]["cases_masked"] is True
        assert feat["properties"]["mask_reason"] == "hidden for your role"


def test_api_key_lifecycle_and_ogc_access() -> None:
    headers = _login("public@demo.in")
    created = client.post(
        "/api/v1/api-keys",
        headers=headers,
        json={
            "name": "Phase 7 Test Key",
            "scopes": ["read:ogc"],
            "rate_limit_per_min": 10,
        },
    )
    assert created.status_code == 201, created.text
    key_data = created.json()
    secret = key_data["secret_key"]
    key_id = key_data["key_id"]
    assert secret.startswith("lg_live_")

    # Secret must not be returned in list endpoint
    listed = client.get("/api/v1/api-keys", headers=headers)
    assert listed.status_code == 200
    assert all("secret_key" not in k for k in listed.json()["keys"])

    # Scoped X-API-Key can read OGC collection but is blocked from export:geojson
    api_headers = {"X-API-Key": secret}
    ogc_res = client.get("/api/v1/ogc/collections/indore_parcels/items?limit=5", headers=api_headers)
    assert ogc_res.status_code == 200
    assert ogc_res.json()["type"] == "FeatureCollection"

    denied = client.get("/api/v1/exports/parcels.geojson?limit=5", headers=api_headers)
    assert denied.status_code == 403

    # Revoke invalidates the key immediately
    rev = client.delete(f"/api/v1/api-keys/{key_id}", headers=headers)
    assert rev.status_code == 200
    after_revoke = client.get("/api/v1/ogc/collections", headers=api_headers)
    assert after_revoke.status_code == 401


def test_admin_audit_logs_endpoint_rbac() -> None:
    pub_headers = _login("public@demo.in")
    assert client.get("/api/v1/admin/audit-logs", headers=pub_headers).status_code == 403

    adm_headers = _login("admin@demo.in")
    logs_res = client.get("/api/v1/admin/audit-logs?limit=10", headers=adm_headers)
    assert logs_res.status_code == 200
    assert isinstance(logs_res.json(), list)
