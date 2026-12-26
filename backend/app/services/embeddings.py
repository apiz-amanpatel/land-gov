import hashlib
import math
import re

from app.core.config import settings

EMBEDDING_DIM = 1536
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def get_embedding_model_name() -> str:
    provider = settings.embedding_provider.strip().lower()
    if provider == "openai":
        return "openai:text-embedding-3-small"
    if provider == "hash":
        return "hash:bow-1536-v1"
    raise ValueError(f"Unsupported EMBEDDING_PROVIDER: {settings.embedding_provider}")


def _hash_embed(text: str) -> list[float]:
    """Deterministic offline 1536-d hashed bag-of-words vector (lexical only, for dev)."""
    vec = [0.0] * EMBEDDING_DIM
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _openai_embed(texts: list[str]) -> list[list[float]]:
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY must be set when EMBEDDING_PROVIDER=openai")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    resp = client.embeddings.create(model="text-embedding-3-small", input=texts)
    vectors = [item.embedding for item in resp.data]
    for v in vectors:
        if len(v) != EMBEDDING_DIM:
            raise ValueError(f"Expected {EMBEDDING_DIM} dimensions, got {len(v)}")
    return vectors


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str]:
    """Return (vectors, embedding_model). Raises ValueError on wrong dimension."""
    model_name = get_embedding_model_name()
    if not texts:
        return [], model_name

    if model_name.startswith("openai:"):
        vectors = _openai_embed(texts)
    else:
        vectors = [_hash_embed(t) for t in texts]

    for v in vectors:
        if len(v) != EMBEDDING_DIM:
            raise ValueError(f"Expected {EMBEDDING_DIM} dimensions, got {len(v)}")
    return vectors, model_name


def embed_query(query: str) -> tuple[list[float], str]:
    vectors, model_name = embed_texts([query])
    return vectors[0], model_name
