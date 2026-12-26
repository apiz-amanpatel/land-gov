from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

DocType = Literal[
    "LEGAL_ACT",
    "POLICY_BRIEF",
    "RESEARCH_PAPER",
    "GAZETTE",
    "CASE_LAW",
]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    doc_id: UUID
    title: str
    doc_type: DocType
    source_url: str | None = None
    object_key: str | None = None
    publication_date: date | None = None
    is_public: bool
    uploaded_by: UUID | None = None
    created_at: datetime


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: UUID
    name: str
    source: str
    format: str
    object_key: str
    sha256: str
    parent_dataset_id: UUID | None = None
    uploaded_by: UUID | None = None
    created_at: datetime
