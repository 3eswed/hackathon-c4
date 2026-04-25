"""
Biologist agent node — uses agent_biologist.yaml prompt via LLMService.

Literature sourcing (all run in parallel, highest priority first):
  1. protocols.io / bio-protocol.org / Nature Protocols / JOVE / OpenWetWare
     → via TavilyService (real published step-by-step methods)
  2. arXiv methods papers
  3. Semantic Scholar papers
  4. LLM recall (fallback if all three above return nothing)
"""
from __future__ import annotations

import logging

from app.services.agents.output_schemas import BiologistOutput
from app.services.agents.state import ProtocolAgentState
from app.services.llm.service import LLMService, get_llm_service
from app.services.search.arxiv import search_arxiv_protocols
from app.services.search.semantic_scholar import SemanticScholarClient
from app.services.search.tavily_service import get_tavily

logger = logging.getLogger(__name__)

_llm = get_llm_service()
_config = LLMService.load_prompt_config("agent_biologist.yaml")


async def biologist_node(state: ProtocolAgentState) -> dict:
    """Generate the experimental protocol grounded in real published literature."""
    analysis = state["question_analysis"]

    import asyncio as _asyncio
    protocol_repos, arxiv_papers, ss_papers = await _asyncio.gather(
        _fetch_protocol_repos(analysis, state["question_text"]),
        _fetch_arxiv_protocols(analysis),
        _fetch_ss_protocols(analysis),
    )
    all_real_papers = protocol_repos + arxiv_papers + ss_papers

    if not all_real_papers:
        logger.info("No external API results — using LLM protocol recall")
        all_real_papers = await _llm_recall_protocols(analysis, state["question_text"])

    literature_context = _format_literature(all_real_papers, state.get("search_results", []))
    feedback_context = state.get("formatted_feedback", {}).get("protocol", "") or ""

    try:
        output: BiologistOutput = await _llm.call(
            _config,
            text=state["question_text"],
            extra_vars={
                "domain": analysis.get("domain", "Unknown"),
                "organism": analysis.get("organism_or_subject", "Not specified"),
                "intervention": analysis.get("intervention", "Not specified"),
                "measurement": analysis.get("measurement", "Not specified"),
                "techniques": ", ".join(analysis.get("techniques", [])),
                "safety_flags": ", ".join(analysis.get("safety_flags", [])),
                "novelty_signal": state.get("novelty_signal", "not_found"),
                "literature": literature_context,
                "feedback": feedback_context,
            },
            response_model=BiologistOutput,
        )
        return {
            "overview": output.overview,
            "hypothesis_restatement": output.hypothesis_restatement,
            "protocol_steps": [s.model_dump() for s in output.steps],
            "safety_precautions": output.safety_precautions,
            "protocol_references": output.references_used,
            "agent_reasoning": output.agent_reasoning,
            "completed_nodes": [*state.get("completed_nodes", []), "biologist"],
        }
    except Exception as exc:
        logger.error("Biologist node failed: %s", exc)
        return {
            "errors": [*state.get("errors", []), f"biologist: {exc}"],
            "completed_nodes": [*state.get("completed_nodes", []), "biologist"],
        }


async def _fetch_protocol_repos(analysis: dict, hypothesis: str) -> list[dict]:
    """Search real protocol repositories via Tavily."""
    tavily = get_tavily()
    if not tavily.is_enabled:
        return []
    try:
        techniques = " ".join(analysis.get("techniques", [])[:3])
        intervention = analysis.get("intervention", "")
        organism = analysis.get("organism_or_subject", "")
        query = f"{intervention} {organism} {techniques} experimental protocol method"
        results = await tavily.search_protocol_repos(query, max_results=5)
        return [
            {
                "title": r["title"],
                "abstract": r["content"],
                "authors": [],
                "year": None,
                "url": r["url"],
                "source": r["source"],
            }
            for r in results
            if r.get("title") and r.get("content")
        ]
    except Exception as exc:
        logger.warning("Protocol repo fetch failed: %s", exc)
        return []


async def _fetch_arxiv_protocols(analysis: dict) -> list[dict]:
    try:
        return await search_arxiv_protocols(
            domain=analysis.get("domain", ""),
            techniques=analysis.get("techniques", []),
            intervention=analysis.get("intervention", ""),
            max_results=5,
        )
    except Exception as exc:
        logger.warning("arXiv fetch failed: %s", exc)
        return []


async def _fetch_ss_protocols(analysis: dict) -> list[dict]:
    try:
        client = SemanticScholarClient()
        query = f"{analysis.get('intervention', '')} {analysis.get('measurement', '')} protocol methods"
        papers = await client.search(query, limit=5)
        return [
            {
                "title": p.get("title", ""),
                "abstract": (p.get("abstract") or "")[:400],
                "authors": [a.get("name", "") for a in p.get("authors", [])[:3]],
                "year": p.get("year"),
                "url": f"https://doi.org/{p.get('externalIds', {}).get('DOI', '')}"
                if p.get("externalIds", {}).get("DOI") else "",
                "source": "semanticscholar",
            }
            for p in papers
        ]
    except Exception as exc:
        logger.warning("Semantic Scholar fetch failed: %s", exc)
        return []


async def _llm_recall_protocols(analysis: dict, hypothesis: str) -> list[dict]:
    """LLM fallback: recall real protocol papers from training knowledge."""
    import json
    try:
        raw = await _llm.raw_complete(
            model="openai/gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a lab protocol expert. Recall up to 4 real published protocols "
                        "or methods papers. Only cite papers that actually exist. "
                        'Return JSON: {"papers": [{"title", "authors": [], '
                        '"year", "doi", "abstract_summary", "source"}]}'
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Hypothesis: {hypothesis}\n"
                        f"Domain: {analysis.get('domain', '')}\n"
                        f"Intervention: {analysis.get('intervention', '')}\n"
                        f"Measurement: {analysis.get('measurement', '')}\n"
                        f"Techniques: {', '.join(analysis.get('techniques', []))}"
                    ),
                },
            ],
            temperature=0.2,
            json_mode=True,
        )
        data = json.loads(raw)
        return [
            {
                "title": p.get("title", ""),
                "abstract": p.get("abstract_summary", ""),
                "authors": p.get("authors", []),
                "year": p.get("year"),
                "url": f"https://doi.org/{p['doi']}" if p.get("doi") else "",
                "source": p.get("source", "llm-recall"),
            }
            for p in data.get("papers", [])
        ]
    except Exception as exc:
        logger.warning("LLM protocol recall failed: %s", exc)
        return []


_PROTOCOL_REPO_SOURCES = {"protocols.io", "bio-protocol", "nature-protocols", "jove", "openwetware"}


def _format_literature(real_papers: list[dict], phase2_refs: list[dict]) -> str:
    sections: list[str] = []

    repo_papers = [p for p in real_papers if p.get("source") in _PROTOCOL_REPO_SOURCES]
    academic_papers = [p for p in real_papers if p.get("source") not in _PROTOCOL_REPO_SOURCES]

    if repo_papers:
        lines = ["[Published Protocols (protocols.io / bio-protocol / Nature Protocols / JOVE) — ground your steps in these:]"]
        for i, p in enumerate(repo_papers[:5]):
            content_snippet = (p.get("abstract") or "")[:450]
            lines.append(
                f"\n[PROTOCOL {i+1}] {p.get('title', 'Untitled')}\n"
                f"    Source: {p.get('source', '?')} | {p.get('url', '')}\n"
                f"    Content: {content_snippet}"
            )
        sections.append("\n".join(lines))

    if academic_papers:
        lines = ["[Methods Papers (arXiv / Semantic Scholar) — cite for scientific grounding:]"]
        for i, p in enumerate(academic_papers[:6]):
            authors_str = ", ".join(p.get("authors", [])[:2])
            if len(p.get("authors", [])) > 2:
                authors_str += " et al."
            abstract_snippet = (p.get("abstract") or "")[:300]
            lines.append(
                f"\n[PAPER {i+1}] {p.get('title', 'Untitled')} — {authors_str} ({p.get('year', 'n.d.')})\n"
                f"    Source: {p.get('source', '?')} | {p.get('url', '')}\n"
                f"    Abstract: {abstract_snippet}"
            )
        sections.append("\n".join(lines))

    if phase2_refs:
        lines = ["\n[Phase 2 Novelty Check — additional context:]"]
        for r in phase2_refs[:3]:
            lines.append(
                f"- {r.get('title', '')} ({r.get('year', '?')}): "
                f"{(r.get('abstract') or '')[:200]}"
            )
        sections.append("\n".join(lines))

    return (
        "\n\n".join(sections)
        if sections
        else "No real literature retrieved — use best-practice knowledge."
    )
