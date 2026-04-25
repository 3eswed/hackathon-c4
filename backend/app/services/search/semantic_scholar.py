"""Semantic Scholar API client for literature retrieval."""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.schemas.search import Reference

logger = logging.getLogger(__name__)


class SemanticScholarClient:
    def __init__(self) -> None:
        settings = get_settings()
        cfg = settings.semantic_scholar
        self._base_url = cfg.base_url
        self._api_key = cfg.api_key
        self._max_results = cfg.max_results
        self._fields = cfg.fields

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {"Accept": "application/json"}
        if self._api_key:
            h["x-api-key"] = self._api_key
        return h

    async def search(self, query: str, limit: Optional[int] = None) -> list[dict[str, Any]]:
        url = f"{self._base_url}/paper/search"
        params = {
            "query": query,
            "limit": limit or self._max_results,
            "fields": self._fields,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                resp = await client.get(url, params=params, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                return data.get("data", [])
            except httpx.HTTPStatusError as e:
                logger.error("Semantic Scholar HTTP error %s: %s", e.response.status_code, query)
                return []
            except Exception as exc:
                logger.error("Semantic Scholar request failed: %s", exc)
                return []

    def _parse_paper(self, paper: dict[str, Any], relevance_score: float = 0.7) -> Reference:
        authors = [a.get("name", "") for a in paper.get("authors", []) if a.get("name")]
        url = None
        open_access = paper.get("openAccessPdf")
        if open_access:
            url = open_access.get("url")
        if not url:
            ext_ids = paper.get("externalIds", {})
            doi = ext_ids.get("DOI")
            if doi:
                url = f"https://doi.org/{doi}"

        return Reference(
            title=paper.get("title", "Unknown Title"),
            authors=authors[:5],
            year=paper.get("year"),
            abstract=paper.get("abstract") or (paper.get("tldr") or {}).get("text"),
            url=url,
            source="semanticscholar",
            relevance_score=relevance_score,
            similarity_type="semantic",
        )

    async def search_and_parse(self, query: str, limit: Optional[int] = None) -> list[Reference]:
        papers = await self.search(query, limit)
        references = []
        for i, paper in enumerate(papers):
            score = max(0.3, 1.0 - (i * 0.05))
            references.append(self._parse_paper(paper, relevance_score=score))
        return references
