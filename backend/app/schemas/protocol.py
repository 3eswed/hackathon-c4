from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ProtocolStep(BaseModel):
    step_number: int
    title: str
    description: str
    duration: Optional[str] = None
    materials_needed: list[str] = Field(default_factory=list)
    critical_notes: list[str] = Field(default_factory=list)
    expected_outcome: Optional[str] = None


# "must" → essential to run the protocol (included in the total by default).
# "optional" → nice-to-have / lab might already own it (excluded by default;
# the user can opt it in from the UI).
Requirement = Literal["must", "optional"]


class MaterialItem(BaseModel):
    name: str
    catalog_number: Optional[str] = None
    supplier: Optional[str] = None
    quantity: str
    unit_price: Optional[float] = None
    total_price: Optional[float] = None
    notes: Optional[str] = None
    url: Optional[str] = None
    requirement: Requirement = "must"


class BudgetLine(BaseModel):
    category: str
    description: str
    quantity: float
    unit: str
    unit_cost: float
    total_cost: float
    notes: Optional[str] = None
    requirement: Requirement = "must"


class TimelinePhase(BaseModel):
    phase_number: int
    name: str
    duration: str
    start_week: int
    end_week: int
    tasks: list[str] = Field(default_factory=list)
    dependencies: list[int] = Field(default_factory=list, description="Phase numbers this depends on")
    deliverables: list[str] = Field(default_factory=list)


class ValidationMetric(BaseModel):
    metric_name: str
    method: str
    success_threshold: str
    failure_threshold: str
    statistical_test: Optional[str] = None
    sample_size_justification: Optional[str] = None


class ProtocolSection(BaseModel):
    steps: list[ProtocolStep] = Field(default_factory=list)
    safety_precautions: list[str] = Field(default_factory=list)
    references_used: list[str] = Field(default_factory=list)


class ProtocolGenerate(BaseModel):
    question_id: str
    search_result_id: Optional[str] = None
    additional_context: Optional[str] = None


class ProtocolUpdateSection(BaseModel):
    section: Literal["protocol", "materials", "budget", "timeline", "validation"]
    data: Any
    change_reason: str = Field(..., description="Why this change was made")
    rating: Optional[int] = Field(None, ge=1, le=5, description="Scientist quality rating 1–5 for the original AI output")


class ProtocolStepUpdate(BaseModel):
    """
    Patch payload for editing a single protocol step. Any field left as None
    inherits the original value, so the frontend can send only the fields the
    scientist actually changed.
    """
    title: Optional[str] = None
    description: Optional[str] = None
    duration: Optional[str] = None
    materials_needed: Optional[list[str]] = None
    critical_notes: Optional[list[str]] = None
    expected_outcome: Optional[str] = None
    change_reason: str = Field(
        ...,
        min_length=3,
        description=(
            "Why the scientist edited this step — stored verbatim and re-used as "
            "few-shot guidance the next time a similar protocol is generated."
        ),
    )
    rating: Optional[int] = Field(
        None,
        ge=1,
        le=5,
        description="Optional 1–5 rating of the original AI step quality.",
    )


class FeedbackEntry(BaseModel):
    section: str
    original_value: Any
    new_value: Any
    reason: str
    rating: Optional[int] = Field(None, ge=1, le=5, description="1-5 rating of the original content")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ProtocolResponse(BaseModel):
    id: str
    question_id: str
    search_result_id: Optional[str] = None
    status: Literal["generating", "ready", "error"] = "generating"

    # Core sections
    overview: Optional[str] = None
    hypothesis_restatement: Optional[str] = None
    protocol: Optional[ProtocolSection] = None
    materials: list[MaterialItem] = Field(default_factory=list)
    budget: list[BudgetLine] = Field(default_factory=list)
    budget_total: Optional[float] = None
    timeline: list[TimelinePhase] = Field(default_factory=list)
    timeline_total_weeks: Optional[int] = None
    validation: list[ValidationMetric] = Field(default_factory=list)

    # Metadata
    domain: Optional[str] = None
    feedback_history: list[FeedbackEntry] = Field(default_factory=list)
    agent_reasoning: Optional[str] = None
    # Per-node failures captured by graph.py — surfaced so the UI can show a
    # warning ("the chemist node failed, materials may be incomplete") instead
    # of silently rendering empty sections.
    agent_errors: Optional[list[str]] = None
    created_at: datetime
    updated_at: datetime


class ProtocolListItem(BaseModel):
    id: str
    question_id: str
    status: str
    overview: Optional[str] = None
    domain: Optional[str] = None
    budget_total: Optional[float] = None
    timeline_total_weeks: Optional[int] = None
    created_at: datetime
    updated_at: datetime
