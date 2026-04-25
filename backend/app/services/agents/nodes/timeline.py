"""Timeline agent node — uses agent_timeline.yaml prompt via LLMService."""
from __future__ import annotations

import logging

from app.services.agents.output_schemas import TimelineOutput
from app.services.agents.state import ProtocolAgentState
from app.services.llm.service import LLMService, get_llm_service

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("agent_timeline.yaml")


async def timeline_node(state: ProtocolAgentState) -> dict:
    """Generate a phased experimental timeline."""
    analysis = state["question_analysis"]
    steps = state.get("protocol_steps", [])

    step_summary = "\n".join(
        f"Step {s.get('step_number', '?')}: {s.get('title', '?')} ({s.get('duration', '?')})"
        for s in steps[:20]
    ) or "No steps available yet"

    feedback_context = state.get("formatted_feedback", {}).get("timeline", "") or ""

    try:
        output: TimelineOutput = await _llm.call(
            _config,
            text=state["question_text"],
            extra_vars={
                "domain": analysis.get("domain", "Unknown"),
                "organism": analysis.get("organism_or_subject", "Not specified"),
                "step_summary": step_summary,
                "feedback": feedback_context,
            },
            response_model=TimelineOutput,
        )
        return {
            "timeline_phases": [p.model_dump() for p in output.timeline_phases],
            "timeline_total_weeks": output.timeline_total_weeks,
            "completed_nodes": [*state.get("completed_nodes", []), "timeline"],
        }
    except Exception as exc:
        logger.error("Timeline node failed: %s", exc)
        return {
            "errors": [*state.get("errors", []), f"timeline: {exc}"],
            "completed_nodes": [*state.get("completed_nodes", []), "timeline"],
        }
