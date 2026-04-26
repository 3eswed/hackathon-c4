"""
TavilyService — general-purpose web search via Tavily for all system areas.

Domains searched per use-case:

  PROTOCOL_REPOS   protocols.io, bio-protocol.org, nature.com/nprot,
                   jove.com, openwetware.org
                   → Biologist node: grounds protocol steps in real published methods

  LITERATURE       semanticscholar.org, pubmed.ncbi.nlm.nih.gov, biorxiv.org,
                   medrxiv.org, ncbi.nlm.nih.gov/pmc
                   → Phase 2: complements arXiv + SS for novelty signal

  SUPPLIER_PRICES  sigmaaldrich.com, thermofisher.com, abcam.com,
                   bio-rad.com, neb.com, atcc.org, addgene.org,
                   qiagen.com, promega.com
                   → Chemist node: real catalog numbers & prices (via product_search.py)

  EQUIPMENT_PRICES harvardapparatus.com, fishersci.com, biocompare.com,
                   labx.com, thermofisher.com
                   → Budget node: real lab equipment / core-facility costs

All methods are no-ops (return []) when TAVILY_API_KEY is not configured.
"""
from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# ── Domain lists ──────────────────────────────────────────────────────────────

PROTOCOL_REPO_DOMAINS = [
    "protocols.io",
    "bio-protocol.org",
    "nature.com",
    "jove.com",
    "openwetware.org",
]

LITERATURE_DOMAINS = [
    "semanticscholar.org",
    "pubmed.ncbi.nlm.nih.gov",
    "biorxiv.org",
    "medrxiv.org",
    "ncbi.nlm.nih.gov",
    "europepmc.org",
]

EQUIPMENT_DOMAINS = [
    "fishersci.com",
    "harvardapparatus.com",
    "biocompare.com",
    "labx.com",
    "thermofisher.com",
    "globalindustrialsupply.com",
]


class TavilyService:
    """Central Tavily wrapper — every system area calls this."""

    def __init__(self) -> None:
        self._key = get_settings().search.tavily_api_key
        self._enabled = bool(self._key)
        if self._enabled:
            from tavily import TavilyClient  # type: ignore[import]
            self._client = TavilyClient(api_key=self._key)
            logger.info("TavilyService: enabled")
        else:
            logger.warning("TavilyService: TAVILY_API_KEY not set — web search disabled")

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    # ── Protocol repositories ─────────────────────────────────────────────────

    async def search_protocol_repos(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Search protocols.io, bio-protocol.org, Nature Protocols, JOVE, OpenWetWare
        for real published experimental protocols.

        Returns list of dicts: {title, url, content, source}
        """
        if not self._enabled:
            return []
        return await self._search(
            query=query,
            include_domains=PROTOCOL_REPO_DOMAINS,
            max_results=max_results,
            search_depth="advanced",
        )

    # ── Academic literature ───────────────────────────────────────────────────

    async def search_literature(
        self,
        query: str,
        max_results: int = 8,
    ) -> list[dict[str, Any]]:
        """
        Search PubMed, bioRxiv, Semantic Scholar, PMC for additional literature.
        Used in Phase 2 novelty check to supplement arXiv + Semantic Scholar API.

        Returns list of dicts: {title, url, content, source}
        """
        if not self._enabled:
            return []
        return await self._search(
            query=query,
            include_domains=LITERATURE_DOMAINS,
            max_results=max_results,
            search_depth="basic",
        )

    # ── Equipment & services pricing ──────────────────────────────────────────

    async def search_equipment_price(
        self,
        equipment_name: str,
    ) -> list[dict[str, Any]]:
        """
        Search for real lab equipment prices (Fisher Scientific, Harvard Apparatus,
        BioCompare, etc.).

        Returns list of dicts: {title, url, content, source}
        """
        if not self._enabled:
            return []
        query = f"{equipment_name} lab price buy quote site:fishersci.com OR site:harvardapparatus.com OR site:biocompare.com"
        return await self._search(
            query=query,
            include_domains=EQUIPMENT_DOMAINS,
            max_results=3,
            search_depth="basic",
        )

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _search(
        self,
        query: str,
        include_domains: list[str],
        max_results: int,
        search_depth: str = "basic",
    ) -> list[dict[str, Any]]:
        import asyncio

        loop = asyncio.get_event_loop()
        # Tavily treats include_domains=[] as "no filter", but some client
        # versions complain about an empty list — only pass the kwarg when we
        # actually want to restrict the search.
        kwargs: dict[str, Any] = {
            "query": query,
            "search_depth": search_depth,
            "max_results": max_results,
        }
        if include_domains:
            kwargs["include_domains"] = include_domains
        try:
            raw = await loop.run_in_executor(
                None,
                lambda: self._client.search(**kwargs),
            )
            results = raw.get("results", [])
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "content": r.get("content", "")[:600],
                    "source": _guess_source(r.get("url", "")),
                }
                for r in results
            ]
        except Exception as exc:
            logger.warning("Tavily search failed [%s]: %s", query[:60], exc)
            return []


def _guess_source(url: str) -> str:
    for domain, label in [
        ("protocols.io", "protocols.io"),
        ("bio-protocol.org", "bio-protocol"),
        ("nature.com", "nature-protocols"),
        ("jove.com", "jove"),
        ("openwetware.org", "openwetware"),
        ("pubmed.ncbi.nlm.nih.gov", "pubmed"),
        ("biorxiv.org", "biorxiv"),
        ("semanticscholar.org", "semantic-scholar"),
        ("ncbi.nlm.nih.gov", "pmc"),
        ("fishersci.com", "fisher-scientific"),
        ("harvardapparatus.com", "harvard-apparatus"),
        ("biocompare.com", "biocompare"),
    ]:
        if domain in url:
            return label
    return "web"


# ── Singleton ─────────────────────────────────────────────────────────────────

_service: TavilyService | None = None


def get_tavily() -> TavilyService:
    global _service
    if _service is None:
        _service = TavilyService()
    return _service
