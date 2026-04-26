"""
Pydantic output schemas for every LLM call in the system.

Used with LLMService.call(response_model=...) which passes the schema directly
to OpenAI's structured-output mode — the LLM is *constrained* to produce JSON
that validates against the model, eliminating parse errors entirely.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

# "must" = essential to run the protocol (included in cost total by default).
# "optional" = nice-to-have or instrument the lab likely already owns
# (excluded by default; user opts it back in from the Budget & Materials tab).
Requirement = Literal["must", "optional"]


# ── Question analysis ─────────────────────────────────────────────────────────

class QuestionAnalysisOutput(BaseModel):
    domain: str
    subdomain: str
    organism_or_subject: Optional[str] = None
    intervention: str
    measurement: str
    expected_outcome: str
    key_variables: list[str]
    keywords: list[str]
    techniques: list[str]
    complexity_score: float = Field(ge=0.0, le=1.0)
    safety_flags: list[str]


# ── Literature recall ─────────────────────────────────────────────────────────

class RecalledPaper(BaseModel):
    title: str
    authors: list[str]
    year: Optional[int] = None
    journal_or_source: Optional[str] = None
    doi: Optional[str] = None
    abstract_summary: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    similarity_type: str = "semantic"


class LiteratureRecallOutput(BaseModel):
    papers: list[RecalledPaper]
    novelty_signal: str  # not_found | similar_work_exists | exact_match_found
    novelty_explanation: str


# ── Literature reranker ───────────────────────────────────────────────────────

class RerankerOutput(BaseModel):
    relevant_indices: list[int]
    novelty_signal: str
    novelty_explanation: str
    relevance_scores: dict[str, float]


# ── Biologist ─────────────────────────────────────────────────────────────────

class ProtocolStepOutput(BaseModel):
    step_number: int
    title: str
    description: str
    duration: Optional[str] = None
    materials_needed: list[str]
    critical_notes: list[str]
    expected_outcome: Optional[str] = None


class BiologistOutput(BaseModel):
    overview: str
    hypothesis_restatement: str
    steps: list[ProtocolStepOutput]
    safety_precautions: list[str]
    references_used: list[str]
    agent_reasoning: str


# ── Chemist ───────────────────────────────────────────────────────────────────

class MaterialItemOutput(BaseModel):
    name: str
    catalog_number: Optional[str] = None
    supplier: Optional[str] = None
    quantity: str
    unit_price: Optional[float] = None
    total_price: Optional[float] = None
    notes: Optional[str] = None
    url: Optional[str] = None
    requirement: Requirement = Field(
        "must",
        description=(
            "'must' if the item is essential to run the protocol; "
            "'optional' if it is a convenience item, a piece of equipment the "
            "lab is likely to already own (microscopes, centrifuges, plate "
            "readers, software licences, etc.), or an enhancement that "
            "improves results but is not required."
        ),
    )


class ChemistOutput(BaseModel):
    materials: list[MaterialItemOutput]


# ── Budget ────────────────────────────────────────────────────────────────────

class BudgetLineOutput(BaseModel):
    category: str
    description: str
    quantity: float
    unit: str
    unit_cost: float
    total_cost: float
    notes: Optional[str] = None
    requirement: Requirement = "must"


class BudgetOutput(BaseModel):
    budget_lines: list[BudgetLineOutput]
    budget_total: float


# ── Timeline ──────────────────────────────────────────────────────────────────

class TimelinePhaseOutput(BaseModel):
    phase_number: int
    name: str
    duration: str
    start_week: int
    end_week: int
    tasks: list[str]
    dependencies: list[int]
    deliverables: list[str]


class TimelineOutput(BaseModel):
    timeline_phases: list[TimelinePhaseOutput]
    timeline_total_weeks: int


# ── Validator ─────────────────────────────────────────────────────────────────

class ValidationMetricOutput(BaseModel):
    metric_name: str
    method: str
    success_threshold: str
    failure_threshold: str
    statistical_test: Optional[str] = None
    sample_size_justification: Optional[str] = None


class ValidatorOutput(BaseModel):
    validation_metrics: list[ValidationMetricOutput]
