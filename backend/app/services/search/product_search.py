"""
ProductSearchService — fetches REAL catalog numbers, prices, and supplier URLs.

Strategy:
  1. If TAVILY_API_KEY is set: search supplier websites via Tavily and extract
     real product data with LLM parsing.
  2. If no key: return None so the chemist node falls back to LLM knowledge
     and marks every item as "⚠ Verify catalog number before ordering".

Supported suppliers queried:
  - Sigma-Aldrich / Millipore Sigma  (sigmaaldrich.com)
  - Thermo Fisher Scientific          (thermofisher.com)
  - Abcam                             (abcam.com)
  - Bio-Rad                           (bio-rad.com)
  - New England Biolabs               (neb.com)
  - ATCC                              (atcc.org)
  - Addgene                           (addgene.org)
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

from app.core.config import get_settings
from app.services.llm.service import get_llm_service

logger = logging.getLogger(__name__)

_SUPPLIER_DOMAINS = [
    "sigmaaldrich.com",
    "thermofisher.com",
    "abcam.com",
    "bio-rad.com",
    "neb.com",
    "atcc.org",
    "addgene.org",
    "qiagen.com",
    "promega.com",
]

_EXTRACT_SYSTEM = """\
You are a lab procurement assistant. Given web search snippets about a laboratory
reagent, extract structured product information.

Return JSON:
{
  "catalog_number": "exact catalog/product number or null",
  "supplier": "supplier name",
  "unit_price": price as float or null,
  "currency": "USD",
  "url": "direct product page URL or null",
  "notes": "size/grade/storage info extracted from snippets"
}

If the snippets don't contain reliable pricing or catalog information, return nulls
for those fields rather than guessing.
"""


class ProductSearchService:
    """Fetches real product data from supplier websites via Tavily."""

    def __init__(self) -> None:
        from app.services.search.tavily_service import get_tavily
        self._tavily = get_tavily()
        self._llm = get_llm_service()
        self._enabled = self._tavily.is_enabled

        if self._enabled:
            logger.info("ProductSearchService: Tavily enabled — real catalog lookups active")
        else:
            logger.warning(
                "ProductSearchService: TAVILY_API_KEY not set — "
                "catalog numbers will be from LLM training data only"
            )

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    async def lookup_material(self, material_name: str) -> Optional[dict[str, Any]]:
        """
        Search supplier sites for a specific material.
        Returns extracted product dict or None if unavailable.
        """
        if not self._enabled:
            return None

        query = f"{material_name} catalog number price"

        try:
            results = await self._tavily._search(
                query=query,
                include_domains=_SUPPLIER_DOMAINS,
                max_results=5,
                search_depth="basic",
            )
            # Convert TavilyService result format to legacy snippet format
            legacy_results = [
                {"url": r["url"], "title": r["title"], "content": r["content"]}
                for r in results
            ]
            snippets = self._format_snippets(legacy_results)
            if not snippets:
                return None

            return await self._extract_product_info(material_name, snippets)

        except Exception as exc:
            logger.warning("Tavily lookup failed for '%s': %s", material_name, exc)
            return None

    async def enrich_materials(
        self,
        materials: list[dict[str, Any]],
        max_lookups: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Enrich a list of LLM-generated materials with real supplier data.
        Runs lookups concurrently (up to max_lookups items).
        """
        import asyncio

        enriched = []
        tasks = [
            self.lookup_material(m.get("name", ""))
            for m in materials[:max_lookups]
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for material, result in zip(materials, results):
            mat = dict(material)
            if isinstance(result, dict) and result:
                # Overwrite with verified real data
                if result.get("catalog_number"):
                    mat["catalog_number"] = result["catalog_number"]
                if result.get("supplier"):
                    mat["supplier"] = result["supplier"]
                if result.get("unit_price") is not None:
                    mat["unit_price"] = result["unit_price"]
                    # Recalculate total if we now have a real unit price
                    # (quantity parsing is best-effort)
                    mat["total_price"] = result["unit_price"]
                if result.get("url"):
                    mat["url"] = result["url"]
                # Mark as web-verified
                existing_notes = mat.get("notes", "")
                mat["notes"] = f"[Web-verified] {result.get('notes', '')} {existing_notes}".strip()
            else:
                # Mark as LLM-knowledge only
                existing_notes = mat.get("notes", "")
                mat["notes"] = (
                    f"⚠ Catalog # from AI training data — verify at supplier before ordering. "
                    f"{existing_notes}"
                ).strip()
            enriched.append(mat)

        # Append any materials beyond max_lookups with the warning flag
        for material in materials[max_lookups:]:
            mat = dict(material)
            mat["notes"] = (
                f"⚠ Catalog # from AI training data — verify at supplier before ordering. "
                f"{mat.get('notes', '')}"
            ).strip()
            enriched.append(mat)

        return enriched

    def _format_snippets(self, results: list[dict]) -> str:
        lines = []
        for r in results[:5]:
            lines.append(
                f"URL: {r.get('url', '')}\n"
                f"Title: {r.get('title', '')}\n"
                f"Content: {r.get('content', '')[:400]}"
            )
        return "\n\n---\n\n".join(lines)

    async def _extract_product_info(
        self, material_name: str, snippets: str
    ) -> Optional[dict[str, Any]]:
        """Use LLM to extract structured product info from Tavily snippets."""
        try:
            raw = await self._llm.raw_complete(
                model="openai/gpt-4o-mini",
                messages=[
                    {"role": "system", "content": _EXTRACT_SYSTEM},
                    {
                        "role": "user",
                        "content": (
                            f"Material: {material_name}\n\n"
                            f"Web Search Snippets:\n{snippets}"
                        ),
                    },
                ],
                temperature=0.0,
                json_mode=True,
            )
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
        except Exception as exc:
            logger.warning("Product info extraction failed for '%s': %s", material_name, exc)
            return None


_service: Optional[ProductSearchService] = None


def get_product_search() -> ProductSearchService:
    global _service
    if _service is None:
        _service = ProductSearchService()
    return _service
