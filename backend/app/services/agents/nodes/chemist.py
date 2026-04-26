"""
Chemist agent node — uses agent_chemist.yaml prompt via LLMService.

Data sourcing for catalog numbers / prices:
  1. LLM generates an initial list with structured output (Pydantic-constrained).
  2. ProductSearchService (Tavily) enriches each item with REAL catalog
     numbers, current prices, and live supplier URLs — when TAVILY_API_KEY
     is configured.
  3. If Tavily is not configured, every item is flagged with
     "⚠ Verify catalog # before ordering".
"""
from __future__ import annotations

import logging

from app.services.agents.output_schemas import ChemistOutput
from app.services.agents.state import ProtocolAgentState
from app.services.llm.service import LLMService, get_llm_service
from app.services.search.product_search import get_product_search

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("agent_chemist.yaml")


async def chemist_node(state: ProtocolAgentState) -> dict:
    """Generate the full materials and reagents list with real supplier data."""
    analysis = state["question_analysis"]
    steps = state.get("protocol_steps", [])

    materials_from_steps = list({
        m for step in steps for m in step.get("materials_needed", [])
    })

    feedback_context = state.get("formatted_feedback", {}).get("materials", "") or ""

    try:
        output: ChemistOutput = await _llm.call(
            _config,
            text=state["question_text"],
            extra_vars={
                "domain": analysis.get("domain", "Unknown"),
                "organism": analysis.get("organism_or_subject", "Not specified"),
                "techniques": ", ".join(analysis.get("techniques", [])),
                "materials_from_steps": "\n".join(f"- {m}" for m in materials_from_steps) or "None listed",
                "feedback": feedback_context,
            },
            response_model=ChemistOutput,
        )
        materials = [m.model_dump() for m in output.materials]

        # ── Real supplier data enrichment ─────────────────────────────────────
        product_search = get_product_search()
        if product_search.is_enabled:
            logger.info(
                "Chemist: enriching %d materials with real supplier data via Tavily",
                len(materials),
            )
            materials = await product_search.enrich_materials(materials)
        else:
            for mat in materials:
                existing = (mat.get("notes") or "").strip()
                prefix = (
                    "Catalog # from AI training data — verify at supplier before ordering."
                )
                mat["notes"] = " ".join(x for x in (prefix, existing) if x).strip()

        return {
            "materials": materials,
            "completed_nodes": [*state.get("completed_nodes", []), "chemist"],
        }
    except Exception as exc:
        logger.error("Chemist node failed: %s", exc)
        return {
            "errors": [*state.get("errors", []), f"chemist: {exc}"],
            "completed_nodes": [*state.get("completed_nodes", []), "chemist"],
        }
