from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


MAX_REFERENCES = 3


class Reference(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    abstract: Optional[str] = None
    url: Optional[str] = None
    source: str = Field(..., description="Source database: semanticscholar, arxiv, etc.")
    relevance_score: float = Field(..., ge=0, le=1)
    similarity_type: str = Field(..., description="semantic | fuzzy | exact")


NoveltySignal = Literal["not_found", "similar_work_exists", "exact_match_found"]


class SearchRequest(BaseModel):
    question_id: str = Field(..., description="Reference to the analyzed question")


class SearchResponse(BaseModel):
    id: str
    question_id: str
    novelty_signal: NoveltySignal
    novelty_explanation: str = Field(..., description="One-paragraph explanation of the novelty assessment")
    # The challenge spec asks for 1–3 references. We cap at MAX_REFERENCES via a
    # `before` validator (instead of `max_length`) so that stale cache payloads
    # or oversize inputs are silently truncated rather than triggering a 500.
    references: list[Reference] = Field(default_factory=list)
    search_duration_ms: int
    created_at: datetime
    cached: bool = False

    @field_validator("references", mode="before")
    @classmethod
    def _cap_references(cls, v: Any) -> Any:
        if isinstance(v, list):
            return v[:MAX_REFERENCES]
        return v
