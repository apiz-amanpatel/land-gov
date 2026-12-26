from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import SyncSessionLocal
from app.main import app

client = TestClient(app)


def _login(email: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Demo@12345"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


def test_workspace_membership_and_permissions() -> None:
    res_tok = _login("researcher@demo.in")
    pub_tok = _login("public@demo.in")
    pol_tok = _login("policy@demo.in")

    assert (
        client.post(
            "/api/v1/workspaces",
            headers={"Authorization": f"Bearer {pub_tok}"},
            json={"name": "Blocked"},
        ).status_code
        == 403
    )

    create_res = client.post(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {res_tok}"},
        json={"name": "Test Workspace Phase 7"},
    )
    assert create_res.status_code == 201
    ws_id = create_res.json()["workspace_id"]

    try:
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_id}",
                headers={"Authorization": f"Bearer {pol_tok}"},
            ).status_code
            == 404
        )

        pol_me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {pol_tok}"},
        ).json()
        add_member = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers={"Authorization": f"Bearer {res_tok}"},
            json={"user_id": pol_me["user_id"], "member_role": "VIEWER"},
        )
        assert add_member.status_code == 201

        add_res = client.post(
            f"/api/v1/workspaces/{ws_id}/resources",
            headers={"Authorization": f"Bearer {pol_tok}"},
            json={
                "resource_type": "DOCUMENT",
                "associated_id": "00000000-0000-0000-0000-000000000001",
            },
        )
        assert add_res.status_code == 403
    finally:
        with SyncSessionLocal() as db:
            db.execute(
                text("DELETE FROM workspaces WHERE workspace_id = :wid"),
                {"wid": ws_id},
            )
            db.commit()
