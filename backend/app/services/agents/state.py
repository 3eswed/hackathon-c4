"""LangGraph shared state for the protocol generation multi-agent pipeline."""
from __future__ import annotations

from typing import Annotated, Any, Optional

from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class ProtocolAgentState(TypedDict):
    """Mutable state threaded through all agent nodes."""

    # Inputs
    question_text: str
    question_analysis: dict[str, Any]
    search_results: list[dict[str, Any]]
    novelty_signal: str
    existing_feedback: list[dict[str, Any]]
    # Pre-formatted few-shot examples keyed by section name
    # e.g. {"protocol": "=== SCIENTIST CORRECTIONS...", "budget": "..."}
    formatted_feedback: dict[str, str]

    # Outputs built up through the graph
    overview: str
    hypothesis_restatement: str
    protocol_steps: list[dict[str, Any]]
    safety_precautions: list[str]
    protocol_references: list[str]
    materials: list[dict[str, Any]]
    budget_lines: list[dict[str, Any]]
    budget_total: float
    timeline_phases: list[dict[str, Any]]
    timeline_total_weeks: int
    validation_metrics: list[dict[str, Any]]
    agent_reasoning: str

    # Control
    errors: list[str]
    completed_nodes: list[str]
