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


def test_nonsense_query_returns_empty_and_null_answer() -> None:
    res_tok = _login("researcher@demo.in")
    res = client.get(
        "/api/v1/search?q=xyzzyquuxnonexistenttoken12345",
        headers={"Authorization": f"Bearer {res_tok}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["results"] == []
    assert body["answer"] is None
