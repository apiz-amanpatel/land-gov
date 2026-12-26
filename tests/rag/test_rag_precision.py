import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import SyncSessionLocal
from app.main import app

client = TestClient(app)
GOLDEN_PATH = Path(__file__).parent / "golden_queries.json"


def _corpus_loaded() -> bool:
    with SyncSessionLocal() as db:
        count = db.execute(text("SELECT COUNT(*) FROM document_chunks")).scalar_one()
        return int(count) > 0


@pytest.mark.skipif(not _corpus_loaded(), reason="Legal corpus not ingested yet")
def test_rag_golden_queries_return_results() -> None:
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@demo.in", "password": "Demo@12345"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    queries = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    for item in queries:
        res = client.get(
            "/api/v1/search",
            params={"q": item["query"], "top_k": 5},
            headers=headers,
        )
        assert res.status_code == 200
        assert len(res.json()["results"]) > 0
