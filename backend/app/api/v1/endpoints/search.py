"""Phase 2: Literature search with novelty signal.

Search strategy (all run in parallel):
  1. Semantic Scholar API  — semantic retrieval
  2. arXiv API             — methods / preprint papers
  3. LLM recall            — LLM recalls papers from training knowledge

Results are merged, fuzzy-rescored, then an LLM reranker produces the final
novelty signal. The LLM layer guarantees a useful result even when external
APIs are unavailable.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from datetime import datetime
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.schemas.search import NoveltySignal, Reference, SearchRequest, SearchResponse
from app.services.database.mongodb import get_database
from app.services.database.redis_client import get_cache
from app.services.search.arxiv import ArxivClient
from app.services.search.fuzzy import score_references_fuzzy
from app.services.search.llm_search import llm_recall_literature
from app.services.search.reranker import rerank_and_assess
from app.services.search.semantic_scholar import SemanticScholarClient
from app.services.search.tavily_service import get_tavily

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/search", tags=["Phase 2 - Literature Search"])


@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run literature search and novelty check for a question",
)
async def run_search(body: SearchRequest) -> SearchResponse:
    db = get_database()
    settings = get_settings()
    cache = get_cache()

    try:
        oid = ObjectId(body.question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question_id")

    question_doc = await db[settings.mongo.col_questions].find_one({"_id": oid})
    if not question_doc:
        raise HTTPException(status_code=404, detail="Question not found")
    if question_doc.get("status") == "analyzing":
        raise HTTPException(status_code=409, detail="Question is still being analyzed. Retry shortly.")

    question_text: str = question_doc["text"]
    analysis: dict[str, Any] = question_doc.get("analysis") or {}

    # Check cache
    cache_key_hash = hashlib.sha256(question_text.encode()).hexdigest()[:16]
    cached = await cache.get("search", cache_key_hash)
    if cached:
        logger.info("Search cache hit for question %s", body.question_id)
        cached["cached"] = True
        cached["question_id"] = body.question_id
        return SearchResponse(**cached)

    start_ms = int(time.time() * 1000)

    # Build queries
    keywords = analysis.get("keywords", [])
    techniques = analysis.get("techniques", [])
    organism = analysis.get("organism_or_subject") or ""
    intervention = analysis.get("intervention") or ""
    measurement = analysis.get("measurement") or ""

    primary_query = f"{intervention} {organism} {' '.join(keywords[:4])}"
    technique_query = f"{' '.join(techniques[:3])} {intervention} {measurement}"
    arxiv_query = f"{intervention} {measurement} protocol"

    ss_client = SemanticScholarClient()
    arxiv_client = ArxivClient()
    tavily = get_tavily()

    # Run all sources in parallel: SS + arXiv + LLM recall + Tavily literature
    tavily_query = f"{intervention} {organism} {' '.join(keywords[:3])} {' '.join(techniques[:2])}"
    (
        ss_primary,
        ss_technique,
        arxiv_papers,
        (llm_refs, llm_signal, llm_explanation),
        tavily_lit_results,
    ) = await asyncio.gather(
        ss_client.search_and_parse(primary_query, limit=10),
        ss_client.search_and_parse(technique_query, limit=8),
        _arxiv_to_refs(arxiv_client, arxiv_query, limit=5),
        llm_recall_literature(question_text, analysis),
        tavily.search_literature(tavily_query, max_results=6),
        return_exceptions=False,
    )
    tavily_refs = _tavily_to_refs(tavily_lit_results)

    # Merge and deduplicate by normalised title
    all_refs_map: dict[str, Reference] = {}
    for ref in [*ss_primary, *ss_technique, *arxiv_papers, *tavily_refs, *llm_refs]:
        key = ref.title.lower().strip()
        if key not in all_refs_map or ref.relevance_score > all_refs_map[key].relevance_score:
            all_refs_map[key] = ref

    all_refs = list(all_refs_map.values())

    # Fuzzy boost
    if all_refs:
        refs_as_dicts = [r.model_dump() for r in all_refs]
        fuzzy_scored = score_references_fuzzy(question_text, refs_as_dicts, title_key="title")
        fuzzy_map: dict[str, float] = {
            r["title"].lower(): score for r, score in fuzzy_scored
        }
        for ref in all_refs:
            fs = fuzzy_map.get(ref.title.lower(), 0.0)
            if fs > 0:
                ref.relevance_score = min(1.0, ref.relevance_score * 0.6 + fs * 0.4)
                if fs > 0.8:
                    ref.similarity_type = "fuzzy"

        all_refs.sort(key=lambda r: r.relevance_score, reverse=True)

    # LLM reranker pass — also determines the final novelty signal.
    # If API sources returned nothing, the reranker only sees LLM-recalled papers
    # (which is still valid) and uses the LLM signal as its primary input.
    if all_refs:
        filtered_refs, novelty_signal, novelty_explanation = await rerank_and_assess(
            question_text,
            all_refs[:20],
            top_k=3,
        )
    else:
        # Pure LLM path — no external results at all
        filtered_refs = llm_refs[:3]
        novelty_signal = llm_signal
        novelty_explanation = llm_explanation
        logger.info("No external API results — using pure LLM novelty assessment")

    end_ms = int(time.time() * 1000)
    duration = end_ms - start_ms
    now = datetime.utcnow()

    # Persist
    doc: dict[str, Any] = {
        "question_id": body.question_id,
        "novelty_signal": novelty_signal,
        "novelty_explanation": novelty_explanation,
        "references": [r.model_dump() for r in filtered_refs],
        "search_duration_ms": duration,
        "created_at": now,
        "cached": False,
    }
    result = await db[settings.mongo.col_search_results].insert_one(doc)
    search_id = str(result.inserted_id)

    # Cache
    cache_payload = {
        "id": search_id,
        "question_id": body.question_id,
        "novelty_signal": novelty_signal,
        "novelty_explanation": novelty_explanation,
        "references": [r.model_dump() for r in filtered_refs],
        "search_duration_ms": duration,
        "created_at": now.isoformat(),
        "cached": False,
    }
    await cache.set(
        "search", cache_key_hash, cache_payload,
        ttl=settings.redis.search_cache_ttl,
    )

    return SearchResponse(
        id=search_id,
        question_id=body.question_id,
        novelty_signal=novelty_signal,
        novelty_explanation=novelty_explanation,
        references=filtered_refs,
        search_duration_ms=duration,
        created_at=now,
        cached=False,
    )


@router.get(
    "/question/{question_id}",
    response_model=SearchResponse,
    summary="Get the most recent search result for a question",
)
async def get_search_for_question(question_id: str) -> SearchResponse:
    db = get_database()
    settings = get_settings()

    cursor = (
        db[settings.mongo.col_search_results]
        .find({"question_id": question_id})
        .sort("created_at", -1)
        .limit(1)
    )
    docs = await cursor.to_list(length=1)
    if not docs:
        raise HTTPException(status_code=404, detail="No search result found for this question")
    return _doc_to_response(docs[0])


def _tavily_to_refs(results: list[dict]) -> list[Reference]:
    """Convert Tavily literature search results to Reference objects."""
    refs = []
    for i, r in enumerate(results):
        title = r.get("title", "").strip()
        if not title:
            continue
        refs.append(
            Reference(
                title=title,
                authors=[],
                year=None,
                abstract=(r.get("content") or "")[:400],
                url=r.get("url"),
                source=r.get("source", "web"),
                relevance_score=max(0.3, 0.75 - i * 0.05),
                similarity_type="semantic",
            )
        )
    return refs


async def _arxiv_to_refs(client: ArxivClient, query: str, limit: int) -> list[Reference]:
    """Convert arXiv results into Reference objects."""
    papers = await client.search(query, max_results=limit)
    refs = []
    for i, p in enumerate(papers):
        refs.append(
            Reference(
                title=p["title"],
                authors=p["authors"],
                year=p.get("year"),
                abstract=p.get("abstract", "")[:400],
                url=p.get("url"),
                source="arxiv",
                relevance_score=max(0.3, 0.8 - i * 0.05),
                similarity_type="semantic",
            )
        )
    return refs


def _doc_to_response(doc: dict[str, Any]) -> SearchResponse:
    return SearchResponse(
        id=str(doc["_id"]),
        question_id=doc["question_id"],
        novelty_signal=doc["novelty_signal"],
        novelty_explanation=doc["novelty_explanation"],
        references=[Reference(**r) for r in doc.get("references", [])],
        search_duration_ms=doc.get("search_duration_ms", 0),
        created_at=doc["created_at"],
        cached=doc.get("cached", False),
    )
