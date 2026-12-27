"""Integration tests for Phase 3 AI Research Assistant, Recommendations & Bilingual Summaries."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str = "public@demo.in", password: str = "Demo@12345") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_assistant_synthesize_not_enough_evidence() -> None:
    resp = client.post(
        "/api/v1/assistant/synthesize",
        json={"question": "xyzzyquuxnonexistentlandstatute"},
        headers=_login("public@demo.in"),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["sufficient_evidence"] is False
    assert "not enough evidence" in body["answer"].lower()


def test_parcel_summary_hindi_and_english_masking() -> None:
    headers = _login("public@demo.in")
    for lang in ("en", "hi"):
        resp = client.get(
            f"/api/v1/summaries/parcel/23000000000001?lang={lang}",
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["lang"] == lang
        assert body["cases_masked"] is True
        assert "hidden for your role" in body["summary"].lower()
