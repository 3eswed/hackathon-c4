"""LLM-native literature recall — structured output via LLMService."""
from __future__ import annotations

import logging
from typing import Any

from app.schemas.search import NoveltySignal, Reference
from app.services.agents.output_schemas import LiteratureRecallOutput
from app.services.llm.service import LLMService, get_llm_service

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("literature_recall.yaml")


async def llm_recall_literature(
    hypothesis: str,
    analysis: dict[str, Any],
) -> tuple[list[Reference], NoveltySignal, str]:
    """
    Ask the LLM to recall real papers from its training knowledge.
    Uses Pydantic structured output — guaranteed valid schema, no json.loads.
    Always succeeds — worst case returns ([], 'not_found', explanation).
    """
    try:
        output: LiteratureRecallOutput = await _llm.call(
            _config,
            text=hypothesis,
            extra_vars={
                "domain": analysis.get("domain", ""),
                "techniques": ", ".join(analysis.get("techniques", [])),
                "intervention": analysis.get("intervention", ""),
                "measurement": analysis.get("measurement", ""),
            },
            response_model=LiteratureRecallOutput,
        )
    except Exception as exc:
        logger.error("LLM literature recall failed: %s", exc)
        return [], "not_found", "Literature assessment unavailable."

    references: list[Reference] = []
    for p in output.papers[:3]:
        doi = p.doi or ""
        source = p.journal_or_source or "llm-recall"
        url = None
        if doi:
            url = f"https://doi.org/{doi}"
        if "arxiv" in source.lower():
            arxiv_id = source.lower().replace("arxiv:", "").strip()
            url = f"https://arxiv.org/abs/{arxiv_id}"
            source = "arxiv"

        references.append(
            Reference(
                title=p.title,
                authors=p.authors[:5],
                year=p.year,
                abstract=p.abstract_summary,
                url=url,
                source=source,
                relevance_score=p.relevance_score,
                similarity_type=p.similarity_type,
            )
        )

    novelty_signal: NoveltySignal = output.novelty_signal  # type: ignore[assignment]
    logger.info("LLM recall: signal=%s, papers=%d", novelty_signal, len(references))
    return references, novelty_signal, output.novelty_explanation
