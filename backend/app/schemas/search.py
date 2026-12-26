from pydantic import BaseModel


class SearchResultItem(BaseModel):
    doc_id: str
    chunk_id: str
    title: str
    section_ref: str | None = None
    content: str
    vector_rank: int | None = None
    bm25_rank: int | None = None
    score: float


class SearchResponse(BaseModel):
    query: str
    answer: str | None = None
    results: list[SearchResultItem]
