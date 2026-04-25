"""arXiv API client — free, no auth required, returns real methods papers."""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

_ARXIV_BASE = "http://export.arxiv.org/api/query"
_ATOM_NS = "http://www.w3.org/2005/Atom"


class ArxivClient:
    async def search(self, query: str, max_results: int = 5) -> list[dict]:
        """Search arXiv and return parsed paper dicts."""
        params = {
            "search_query": f"all:{query}",
            "max_results": max_results,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        async with httpx.AsyncClient(timeout=15) as client:
            try:
                resp = await client.get(_ARXIV_BASE, params=params)
                resp.raise_for_status()
                return self._parse(resp.text)
            except Exception as exc:
                logger.warning("arXiv search failed: %s", exc)
                return []

    def _parse(self, xml_text: str) -> list[dict]:
        root = ET.fromstring(xml_text)
        papers = []
        for entry in root.findall(f"{{{_ATOM_NS}}}entry"):
            title_el = entry.find(f"{{{_ATOM_NS}}}title")
            summary_el = entry.find(f"{{{_ATOM_NS}}}summary")
            id_el = entry.find(f"{{{_ATOM_NS}}}id")
            authors = [
                a.find(f"{{{_ATOM_NS}}}name").text or ""
                for a in entry.findall(f"{{{_ATOM_NS}}}author")
                if a.find(f"{{{_ATOM_NS}}}name") is not None
            ]
            published_el = entry.find(f"{{{_ATOM_NS}}}published")
            year = None
            if published_el is not None and published_el.text:
                try:
                    year = int(published_el.text[:4])
                except ValueError:
                    pass

            papers.append({
                "title": (title_el.text or "").strip().replace("\n", " "),
                "abstract": (summary_el.text or "").strip().replace("\n", " ") if summary_el is not None else "",
                "url": (id_el.text or "").strip() if id_el is not None else "",
                "authors": authors[:5],
                "year": year,
                "source": "arxiv",
            })
        return papers


async def search_arxiv_protocols(
    domain: str,
    techniques: list[str],
    intervention: str,
    max_results: int = 5,
) -> list[dict]:
    """
    Targeted arXiv search for methods/protocol papers relevant to the experiment.
    Returns raw dicts ready to inject into agent prompts.
    """
    client = ArxivClient()
    query_parts = [intervention]
    if techniques:
        query_parts.append(techniques[0])
    if domain:
        query_parts.append(domain)
    query_parts.append("protocol method")

    query = " ".join(query_parts[:4])
    return await client.search(query, max_results=max_results)
