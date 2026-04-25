"""LLM-based reranker — structured output via LLMService."""
from __future__ import annotations

import logging

from app.schemas.search import NoveltySignal, Reference
from app.services.agents.output_schemas import RerankerOutput
from app.services.llm.service import LLMService, get_llm_service

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("literature_reranker.yaml")


async def rerank_and_assess(
    hypothesis: str,
    candidates: list[Reference],
    top_k: int = 3,
) -> tuple[list[Reference], NoveltySignal, str]:
    """
    Use LLM to rerank candidates and produce a novelty signal.
    Uses Pydantic structured output — guaranteed valid schema, no json.loads.
    Returns (filtered_references, novelty_signal, explanation).
    """
    if not candidates:
        return [], "not_found", (
            "No papers were retrieved from external sources or LLM recall for this hypothesis. "
            "This may indicate a genuinely novel experiment with no prior published work."
        )

    paper_lines = []
    for i, ref in enumerate(candidates[:20]):
        abstract_snippet = (ref.abstract or "")[:300]
        paper_lines.append(
            f"[{i}] Title: {ref.title}\n"
            f"    Year: {ref.year or 'unknown'}\n"
            f"    Abstract: {abstract_snippet}"
        )
    papers_str = "\n\n".join(paper_lines)

    try:
        output: RerankerOutput = await _llm.call(
            _config,
            text=hypothesis,
            extra_vars={"papers": papers_str},
            response_model=RerankerOutput,
        )
    except Exception as exc:
        logger.error("Reranker LLM failed: %s", exc)
        fallback_signal: NoveltySignal = "similar_work_exists" if candidates else "not_found"
        return (
            candidates[:top_k],
            fallback_signal,
            "Reranking unavailable — returning top retrieved results.",
        )

    filtered: list[Reference] = []
    for idx in output.relevant_indices[:top_k]:
        if 0 <= idx < len(candidates):
            ref = candidates[idx].model_copy()
            ref.relevance_score = round(
                min(1.0, max(0.0, float(output.relevance_scores.get(str(idx), ref.relevance_score)))),
                3,
            )
            filtered.append(ref)

    novelty_signal: NoveltySignal = output.novelty_signal  # type: ignore[assignment]
    return filtered, novelty_signal, output.novelty_explanation
