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


def test_workspace_comments_requires_auth() -> None:
    resp = client.get(
        "/api/v1/workspaces/00000000-0000-0000-0000-000000000001/comments"
    )
    assert resp.status_code == 401


def test_workspace_comments_non_member_403() -> None:
    resp = client.get(
        "/api/v1/workspaces/00000000-0000-0000-0000-000000000001/comments",
        headers=_login(),
    )
    assert resp.status_code == 403
