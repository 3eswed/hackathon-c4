"""Validator agent node — uses agent_validator.yaml prompt via LLMService."""
from __future__ import annotations

import logging

from app.services.agents.output_schemas import ValidatorOutput
from app.services.agents.state import ProtocolAgentState
from app.services.llm.service import LLMService, get_llm_service

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("agent_validator.yaml")


async def validator_node(state: ProtocolAgentState) -> dict:
    """Generate the validation approach and success/failure metrics."""
    analysis = state["question_analysis"]
    feedback_context = state.get("formatted_feedback", {}).get("validation", "") or ""

    try:
        output: ValidatorOutput = await _llm.call(
            _config,
            text=state["question_text"],
            extra_vars={
                "domain": analysis.get("domain", "Unknown"),
                "measurement": analysis.get("measurement", "Not specified"),
                "expected_outcome": analysis.get("expected_outcome", "Not specified"),
                "techniques": ", ".join(analysis.get("techniques", [])),
                "feedback": feedback_context,
            },
            response_model=ValidatorOutput,
        )
        return {
            "validation_metrics": [m.model_dump() for m in output.validation_metrics],
            "completed_nodes": [*state.get("completed_nodes", []), "validator"],
        }
    except Exception as exc:
        logger.error("Validator node failed: %s", exc)
        return {
            "errors": [*state.get("errors", []), f"validator: {exc}"],
            "completed_nodes": [*state.get("completed_nodes", []), "validator"],
        }
