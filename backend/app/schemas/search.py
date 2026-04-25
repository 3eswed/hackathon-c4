from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl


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
    references: list[Reference] = Field(default_factory=list, max_length=3)
    search_duration_ms: int
    created_at: datetime
    cached: bool = False
