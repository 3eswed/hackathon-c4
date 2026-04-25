"""
Budget agent node — uses agent_budget.yaml prompt via LLMService.

Equipment pricing:
  - If TAVILY_API_KEY is set: fetches real quotes from Fisher Scientific,
    Harvard Apparatus, BioCompare for key equipment items.
  - Otherwise: LLM uses training-data estimates (marked with ⚠).
"""
from __future__ import annotations

import asyncio
import logging

from app.services.agents.output_schemas import BudgetOutput
from app.services.agents.state import ProtocolAgentState
from app.services.llm.service import LLMService, get_llm_service
from app.services.search.tavily_service import get_tavily

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("agent_budget.yaml")

_EQUIPMENT_KEYWORDS = [
    "centrifuge", "microscope", "flow cytometer", "spectrophotometer",
    "thermocycler", "pcr machine", "sequencer", "incubator", "biosafety cabinet",
    "ELISA reader", "plate reader", "gel electrophoresis", "western blot system",
]


async def budget_node(state: ProtocolAgentState) -> dict:
    """Generate a detailed budget breakdown with real equipment pricing where available."""
    analysis = state["question_analysis"]
    materials = state.get("materials", [])

    materials_summary = "\n".join(
        f"- {m.get('name', '?')}: ${m.get('total_price', 0) or 0:.2f}"
        for m in materials
    )
    materials_subtotal = sum(m.get("total_price", 0) or 0 for m in materials)
    equipment_context = await _fetch_equipment_prices(analysis)
    feedback_context = state.get("formatted_feedback", {}).get("budget", "") or ""

    try:
        output: BudgetOutput = await _llm.call(
            _config,
            text=state["question_text"],
            extra_vars={
                "domain": analysis.get("domain", "Unknown"),
                "organism": analysis.get("organism_or_subject", "Not specified"),
                "materials_subtotal": f"{materials_subtotal:.2f}",
                "materials_summary": materials_summary or "No materials costed yet",
                "equipment_prices": equipment_context,
                "feedback": feedback_context,
            },
            response_model=BudgetOutput,
        )
        lines = [line.model_dump() for line in output.budget_lines]
        total = output.budget_total or sum(line.get("total_cost", 0) for line in lines)
        return {
            "budget_lines": lines,
            "budget_total": round(total, 2),
            "completed_nodes": [*state.get("completed_nodes", []), "budget"],
        }
    except Exception as exc:
        logger.error("Budget node failed: %s", exc)
        return {
            "errors": [*state.get("errors", []), f"budget: {exc}"],
            "completed_nodes": [*state.get("completed_nodes", []), "budget"],
        }


async def _fetch_equipment_prices(analysis: dict) -> str:
    """Fetch real equipment prices from supplier sites via Tavily."""
    tavily = get_tavily()
    if not tavily.is_enabled:
        return "No real-time equipment pricing available — use standard academic facility rates."

    techniques = analysis.get("techniques", [])
    relevant = [
        kw for kw in _EQUIPMENT_KEYWORDS
        if any(kw.lower() in t.lower() or t.lower() in kw.lower() for t in techniques)
    ][:3]

    if not relevant:
        domain = analysis.get("domain", "")
        relevant = [f"{domain} lab equipment"]

    results = await asyncio.gather(
        *[tavily.search_equipment_price(eq) for eq in relevant],
        return_exceptions=True,
    )

    lines = ["[Real Equipment Price Data — use these for your Equipment budget lines:]"]
    found_any = False
    for eq, res in zip(relevant, results):
        if isinstance(res, list) and res:
            found_any = True
            lines.append(f"\n{eq.title()}:")
            for r in res[:2]:
                lines.append(f"  - {r.get('title', '')}: {r.get('content', '')[:200]}")
                if r.get("url"):
                    lines.append(f"    URL: {r['url']}")

    if not found_any:
        return "No equipment price data retrieved — use standard academic facility rates."

    return "\n".join(lines)
