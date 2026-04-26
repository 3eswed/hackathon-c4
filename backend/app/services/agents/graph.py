"""LangGraph multi-agent protocol generation pipeline."""
from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, StateGraph

from app.services.agents.nodes.biologist import biologist_node
from app.services.agents.nodes.budget import budget_node
from app.services.agents.nodes.chemist import chemist_node
from app.services.agents.nodes.timeline import timeline_node
from app.services.agents.nodes.validator import validator_node
from app.services.agents.state import ProtocolAgentState

logger = logging.getLogger(__name__)


def _build_graph() -> Any:
    """Construct the LangGraph sequential pipeline for protocol generation.

    Sequential order guarantees each node sees the full accumulated state from
    all prior nodes — avoiding state-merge conflicts from fan-out branches.

    biologist → chemist → timeline → budget → validator → END

    Timeline runs before budget so budget can use timeline_total_weeks as the
    authoritative duration for personnel and animal-housing line items.
    """
    graph = StateGraph(ProtocolAgentState)

    graph.add_node("biologist", biologist_node)
    graph.add_node("chemist", chemist_node)
    graph.add_node("timeline", timeline_node)
    graph.add_node("budget", budget_node)
    graph.add_node("validator", validator_node)

    graph.set_entry_point("biologist")
    graph.add_edge("biologist", "chemist")
    graph.add_edge("chemist", "timeline")
    graph.add_edge("timeline", "budget")
    graph.add_edge("budget", "validator")
    graph.add_edge("validator", END)

    return graph.compile()


_compiled_graph = None


def get_protocol_graph() -> Any:
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = _build_graph()
    return _compiled_graph


async def run_protocol_generation(
    question_text: str,
    question_analysis: dict[str, Any],
    search_results: list[dict[str, Any]],
    novelty_signal: str,
    existing_feedback: list[dict[str, Any]],
    formatted_feedback: dict[str, str] | None = None,
) -> ProtocolAgentState:
    """Run the full multi-agent pipeline and return the final state."""
    initial_state: ProtocolAgentState = {
        "question_text": question_text,
        "question_analysis": question_analysis,
        "search_results": search_results,
        "novelty_signal": novelty_signal,
        "existing_feedback": existing_feedback,
        "formatted_feedback": formatted_feedback or {},
        "overview": "",
        "hypothesis_restatement": "",
        "protocol_steps": [],
        "safety_precautions": [],
        "protocol_references": [],
        "materials": [],
        "budget_lines": [],
        "budget_total": 0.0,
        "timeline_phases": [],
        "timeline_total_weeks": 0,
        "validation_metrics": [],
        "agent_reasoning": "",
        "errors": [],
        "completed_nodes": [],
    }

    graph = get_protocol_graph()
    config = {"recursion_limit": 25}

    try:
        final_state = await graph.ainvoke(initial_state, config=config)
        return final_state
    except Exception as exc:
        logger.error("Protocol graph execution failed: %s", exc)
        initial_state["errors"] = [str(exc)]
        return initial_state
