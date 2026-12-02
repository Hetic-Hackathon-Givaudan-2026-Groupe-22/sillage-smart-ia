from __future__ import annotations
from datetime import date
from typing import Any
from pydantic import BaseModel, Field, field_validator


class ReportRequest(BaseModel):
    topic_id: str = Field(min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9_\-.]+$")
    question: str = Field(min_length=5, max_length=1500)
    markets: list[str] = Field(default_factory=list, max_length=5)
    as_of_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    agent1_payload: dict[str, Any] | None = None
    agent2_payload: dict[str, Any] | None = None
    top_k: int = Field(default=5, ge=1, le=8)
    use_llm: bool = True
    strict_historical: bool = True

    @field_validator('markets')
    @classmethod
    def check_markets(cls, values: list[str]) -> list[str]:
        cleaned = [v.upper() for v in values]
        if any(len(v) != 2 or not v.isalpha() for v in cleaned):
            raise ValueError('markets: ISO2 attendu')
        if len(set(cleaned)) != len(cleaned):
            raise ValueError('duplicate markets')
        return cleaned

    @field_validator('as_of_month')
    @classmethod
    def valid_month(cls, s: str) -> str:
        y,m=map(int,s.split('-'))
        date(y,m,1)
        return s


class RetrievedChunk(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    published_at: str
    available_at: str
    source_url: str
    source_type: str
    markets: list[str]
    topic_ids: list[str]
    page: int | None = None
    score: float
    excerpt: str
    rights_status: str
