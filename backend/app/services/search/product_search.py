"""
ProductSearchService — fetches REAL catalog numbers, prices, and supplier URLs.

Strategy (multi-stage to maximise price coverage):

  Stage 1  Categorise the item (animal / cell-line / chow / antibody / reagent /
           kit / consumable / equipment / software). Each category has its own
           domain whitelist and query template — searching for "C57BL/6 mouse
           price" on sigmaaldrich.com is hopeless; you need criver.com / jax.org.

  Stage 2  Targeted Tavily search restricted to the category-specific domains.

  Stage 3  If the LLM extractor cannot recover a price from those snippets,
           fall back to an UNRESTRICTED Tavily search ("{name} price GBP" with
           no include_domains) so vendor blogs, distributor catalogs and
           comparison sites are reachable.

  Stage 4  As a last resort ask the LLM for an estimate based on category and
           pack size. The note is tagged "Estimated price …" so users see this
           is not a verified quote.

If TAVILY_API_KEY is not set the whole pipeline degrades gracefully to the
chemist's original LLM-supplied numbers, with a "verify before ordering" note.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from app.services.llm.service import get_llm_service

logger = logging.getLogger(__name__)


# ── Category-specific domain whitelists ──────────────────────────────────────
#
# These are the sites Tavily is allowed to hit for each category. A wider list
# = better recall; we keep them ordered with the *most likely* to publish a
# price first so Tavily ranks them well.

_REAGENT_DOMAINS = [
    "sigmaaldrich.com",
    "thermofisher.com",
    "fishersci.com",
    "vwr.com",
    "neb.com",
    "bio-rad.com",
    "promega.com",
    "qiagen.com",
    "rndsystems.com",
    "santacruzbiotechnology.com",
    "millipore.com",
    "merckmillipore.com",
]

_ANTIBODY_DOMAINS = [
    "abcam.com",
    "cellsignal.com",
    "rndsystems.com",
    "thermofisher.com",
    "santacruzbiotechnology.com",
    "biolegend.com",
]

_CELL_LINE_DOMAINS = [
    "atcc.org",
    "dsmz.de",
    "cellbiologics.com",
    "lonza.com",
    "thermofisher.com",
]

_ANIMAL_DOMAINS = [
    "criver.com",          # Charles River
    "jax.org",             # The Jackson Laboratory
    "envigo.com",
    "taconic.com",
    "janvier-labs.com",
]

_CHOW_DOMAINS = [
    "labdiet.com",
    "researchdiets.com",
    "envigo.com",
    "ssniff.com",
    "altromin.com",
]

_EQUIPMENT_DOMAINS = [
    "fishersci.com",
    "vwr.com",
    "harvardapparatus.com",
    "biocompare.com",
    "labx.com",
    "thermofisher.com",
    "thomassci.com",
]

_SOFTWARE_DOMAINS = [
    "graphpad.com",
    "originlab.com",
    "mathworks.com",
    "imagej.net",
    "softwareadvice.com",
    "g2.com",
]


# ── Category detection ───────────────────────────────────────────────────────

# Order matters: more specific patterns first.
_CATEGORY_PATTERNS: list[tuple[str, list[str]]] = [
    ("animal", [
        "mouse", "mice", "rat", "rats", "rabbit", "rabbits",
        "c57bl/6", "balb/c", "sprague", "wistar", "fischer",
        "zebrafish", "drosophila",
    ]),
    ("cell_line", [
        "atcc", "cell line", "hek293", "mcf-7", "hela", "hepg2",
        "cho cells", "fibroblast", "feeder cells", "mef ",
        "stem cell", "ipsc", "ips cell", "primary cell",
        "lactobacillus", "e. coli", "saccharomyces",
        "yeast", "bacteria", "culture",
    ]),
    ("chow", [
        "chow", "diet", "feed", "rodent food",
    ]),
    ("antibody", [
        "antibody", "anti-", "anti ", "igg", "igm", "polyclonal",
        "monoclonal", "isotype",
    ]),
    ("kit", [
        "kit", "assay", "elisa",
    ]),
    ("software", [
        "software", "license", "graphpad", "prism", "matlab",
        "imagej", "spss", "stata", "r studio",
    ]),
    ("equipment", [
        "spectrometer", "microscope", "centrifuge", "incubator",
        "thermocycler", "pcr machine", "plate reader",
        "fluorometer", "luminometer", "balance", "shaker",
        "rotator", "freezer", "fridge", "rental",
    ]),
    ("consumable", [
        "needle", "syringe", "tube", "tip", "plate ", "well plate",
        "flask", "dish", "petri", "filter", "membrane", "pipette",
        "glove", "tissue paper",
    ]),
]


def _categorize(name: str) -> str:
    """Best-effort classifier. Defaults to 'reagent'."""
    n = name.lower()
    for category, patterns in _CATEGORY_PATTERNS:
        if any(p in n for p in patterns):
            return category
    return "reagent"


_CATEGORY_DOMAINS: dict[str, list[str]] = {
    "animal": _ANIMAL_DOMAINS,
    "cell_line": _CELL_LINE_DOMAINS,
    "chow": _CHOW_DOMAINS,
    "antibody": _ANTIBODY_DOMAINS,
    "kit": _REAGENT_DOMAINS,
    "software": _SOFTWARE_DOMAINS,
    "equipment": _EQUIPMENT_DOMAINS,
    "consumable": _REAGENT_DOMAINS,
    "reagent": _REAGENT_DOMAINS,
}


# ── LLM prompts ──────────────────────────────────────────────────────────────

_EXTRACT_SYSTEM = """\
You are a lab procurement assistant. Given web search snippets about a laboratory
item, extract structured product information.

Return STRICT JSON:
{
  "catalog_number": "exact catalog/product number, or null",
  "supplier": "supplier name, or null",
  "unit_price": <price as number in GBP, or null>,
  "currency_seen": "GBP|USD|EUR or null",
  "url": "direct product page URL, or null",
  "notes": "size/grade/storage info distilled from snippets (<= 30 words)"
}

Rules:
- If the snippet shows a USD or EUR price, convert to GBP using
  USD * 0.79  and  EUR * 0.85, and put the original currency in `currency_seen`.
- Catalog numbers are short alphanumeric strings (e.g. ab15098, A3256, 46640).
  If you find one, return it even when no price is visible.
- ONLY return null for `unit_price` when the snippets show no price at all and
  no comparable list price for similar pack sizes.
- Never invent a catalog number; if no clear catalog # appears, return null.
"""

_ESTIMATE_SYSTEM = """\
You are a lab procurement specialist. The user could not find an online price
for this item. Provide a REASONABLE academic-pricing estimate in GBP.

Return STRICT JSON:
{
  "unit_price": <price in GBP, number>,
  "rationale": "one short sentence explaining the estimate"
}

Calibration:
- Live mice (C57BL/6, BALB/c): ~£25–40 each from UK suppliers.
- Standard rodent chow: ~£40–80 per 25 kg bag.
- Common cell-line vials (ATCC/DSMZ): ~£300–600 per vial.
- Software academic licences (GraphPad Prism etc.): ~£200–600 per seat / year.
- Plate readers / fluorimeters rental: ~£150–400 per day, or ~£20–60 per hour.
- Be conservative — under-estimate rather than over-estimate.
"""


# ── Service ──────────────────────────────────────────────────────────────────


class ProductSearchService:
    """Fetches real product data from supplier websites via Tavily."""

    def __init__(self) -> None:
        from app.services.search.tavily_service import get_tavily

        self._tavily = get_tavily()
        self._llm = get_llm_service()
        self._enabled = self._tavily.is_enabled

        if self._enabled:
            logger.info(
                "ProductSearchService: Tavily enabled — multi-stage real catalog lookups active"
            )
        else:
            logger.warning(
                "ProductSearchService: TAVILY_API_KEY not set — "
                "catalog numbers will be from LLM training data only"
            )

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    # ── Public API ────────────────────────────────────────────────────────────

    async def lookup_material(self, material_name: str) -> Optional[dict[str, Any]]:
        """
        Multi-stage product search. Returns a dict with catalog/price fields,
        or None if every stage failed (very rare — Stage 4 LLM estimate almost
        always returns something).
        """
        if not self._enabled:
            return None

        category = _categorize(material_name)
        domains = _CATEGORY_DOMAINS.get(category, _REAGENT_DOMAINS)

        # ── Stage 2: targeted, domain-restricted Tavily search ───────────────
        info = await self._search_and_extract(
            material_name=material_name,
            query=self._build_query(material_name, category),
            include_domains=domains,
            search_depth="advanced",
        )
        if info and info.get("unit_price") is not None:
            info["_source"] = "web_targeted"
            return info

        # Remember the partial result (catalog # / supplier) if we got one,
        # so we can still report it even when only the price is missing.
        partial = info or {}

        # ── Stage 3: unrestricted Tavily web search ──────────────────────────
        broad = await self._search_and_extract(
            material_name=material_name,
            query=f"{material_name} price GBP buy lab",
            include_domains=None,
            search_depth="basic",
        )
        if broad and broad.get("unit_price") is not None:
            broad["_source"] = "web_broad"
            # Keep the better catalog/supplier from whichever stage found one.
            for k in ("catalog_number", "supplier", "url"):
                if not broad.get(k) and partial.get(k):
                    broad[k] = partial[k]
            return broad

        if broad:
            for k, v in broad.items():
                if v and not partial.get(k):
                    partial[k] = v

        # ── Stage 4: LLM estimate fallback ───────────────────────────────────
        estimate = await self._llm_estimate(material_name, category)
        if estimate is not None:
            partial["unit_price"] = estimate["unit_price"]
            partial["notes"] = (
                f"Estimated price (no online listing found). "
                f"{estimate['rationale']}"
            )
            partial["_source"] = "llm_estimate"
            return partial

        return partial or None

    async def enrich_materials(
        self,
        materials: list[dict[str, Any]],
        max_lookups: int = 30,
    ) -> list[dict[str, Any]]:
        """
        Enrich a list of LLM-generated materials with real supplier data.
        Runs lookups concurrently (capped at `max_lookups` to control cost).
        """
        import asyncio

        tasks = [
            self.lookup_material(m.get("name", ""))
            for m in materials[:max_lookups]
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        enriched: list[dict[str, Any]] = []
        for material, result in zip(materials, results):
            mat = dict(material)
            if isinstance(result, dict) and result:
                self._merge_lookup_into_material(mat, result)
            else:
                self._mark_unverified(mat)
            enriched.append(mat)

        # Anything beyond `max_lookups` keeps the LLM-supplied values but is
        # tagged for verification.
        for material in materials[max_lookups:]:
            mat = dict(material)
            self._mark_unverified(mat)
            enriched.append(mat)

        return enriched

    # ── Internals ────────────────────────────────────────────────────────────

    @staticmethod
    def _build_query(name: str, category: str) -> str:
        """Category-specific query templates for better Tavily recall."""
        if category == "animal":
            return f"{name} price per mouse research supplier UK"
        if category == "chow":
            return f"{name} rodent diet price catalog"
        if category == "cell_line":
            return f"{name} ATCC catalog price vial"
        if category == "antibody":
            return f"{name} antibody catalog datasheet price"
        if category == "software":
            return f"{name} academic license price"
        if category == "equipment":
            return f"{name} lab price quote rental hire"
        if category == "consumable":
            return f"{name} pack price catalog laboratory"
        # default reagent / kit
        return f"{name} catalog number price size GBP"

    async def _search_and_extract(
        self,
        material_name: str,
        query: str,
        include_domains: Optional[list[str]],
        search_depth: str,
    ) -> Optional[dict[str, Any]]:
        try:
            results = await self._tavily._search(
                query=query,
                include_domains=include_domains or [],
                max_results=5,
                search_depth=search_depth,
            )
        except Exception as exc:
            logger.warning("Tavily search failed for '%s': %s", material_name, exc)
            return None

        snippets = self._format_snippets(
            [{"url": r["url"], "title": r["title"], "content": r["content"]} for r in results]
        )
        if not snippets:
            return None

        return await self._extract_product_info(material_name, snippets)

    async def _extract_product_info(
        self, material_name: str, snippets: str
    ) -> Optional[dict[str, Any]]:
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
            if not isinstance(data, dict):
                return None
            # Coerce price to float if the LLM returned a string like "£125".
            price = data.get("unit_price")
            if isinstance(price, str):
                m = re.search(r"[\d]+(?:\.[\d]+)?", price.replace(",", ""))
                data["unit_price"] = float(m.group()) if m else None
            elif isinstance(price, (int, float)):
                data["unit_price"] = float(price)
            else:
                data["unit_price"] = None
            return data
        except Exception as exc:
            logger.warning(
                "Product info extraction failed for '%s': %s", material_name, exc
            )
            return None

    async def _llm_estimate(
        self, material_name: str, category: str
    ) -> Optional[dict[str, Any]]:
        """Stage 4: ask the LLM for a defensible academic-pricing estimate."""
        try:
            raw = await self._llm.raw_complete(
                model="openai/gpt-4o-mini",
                messages=[
                    {"role": "system", "content": _ESTIMATE_SYSTEM},
                    {
                        "role": "user",
                        "content": (
                            f"Category: {category}\n"
                            f"Item: {material_name}\n"
                            "Estimate the per-unit price in GBP."
                        ),
                    },
                ],
                temperature=0.0,
                json_mode=True,
            )
            data = json.loads(raw)
            price = data.get("unit_price")
            if isinstance(price, str):
                m = re.search(r"[\d]+(?:\.[\d]+)?", price.replace(",", ""))
                price = float(m.group()) if m else None
            if not isinstance(price, (int, float)):
                return None
            return {
                "unit_price": float(price),
                "rationale": data.get("rationale", "Academic-pricing estimate."),
            }
        except Exception as exc:
            logger.warning("LLM price estimate failed for '%s': %s", material_name, exc)
            return None

    @staticmethod
    def _merge_lookup_into_material(
        mat: dict[str, Any], result: dict[str, Any]
    ) -> None:
        """Apply lookup result on top of the chemist's LLM-generated material."""
        if result.get("catalog_number"):
            mat["catalog_number"] = result["catalog_number"]
        if result.get("supplier"):
            mat["supplier"] = result["supplier"]
        if result.get("url"):
            mat["url"] = result["url"]

        unit_price = result.get("unit_price")
        if isinstance(unit_price, (int, float)):
            mat["unit_price"] = float(unit_price)
            # Recompute total = unit_price * quantity_count whenever we have
            # a parseable integer count in the quantity string. Falls back to
            # unit_price when we can't parse one.
            mat["total_price"] = _recompute_total(unit_price, mat.get("quantity", ""))

        # Build a clean, single-line note. We deliberately do NOT emit visible
        # `[Web-verified]` / `[Estimated]` prefixes — the catalog-link in the
        # UI already signals real data, and estimate rationales start with
        # "Estimated price …" which is self-describing.
        notes = (result.get("notes") or "").strip()
        existing = (mat.get("notes") or "").strip()
        mat["notes"] = " ".join(x for x in (notes, existing) if x).strip() or None

    @staticmethod
    def _mark_unverified(mat: dict[str, Any]) -> None:
        existing = (mat.get("notes") or "").strip()
        prefix = "Catalog # from AI training data — verify at supplier before ordering."
        mat["notes"] = " ".join(x for x in (prefix, existing) if x).strip()

    @staticmethod
    def _format_snippets(results: list[dict]) -> str:
        lines = []
        for r in results[:5]:
            lines.append(
                f"URL: {r.get('url', '')}\n"
                f"Title: {r.get('title', '')}\n"
                f"Content: {r.get('content', '')[:500]}"
            )
        return "\n\n---\n\n".join(lines)


# ── Helpers ──────────────────────────────────────────────────────────────────


def _recompute_total(unit_price: float, quantity: str) -> float:
    """
    Best-effort: pull the leading integer / float from a quantity string like
    '20 mice', '4 x 10^6 cells', '500 mL', '12 hours' and multiply.
    Falls back to the unit price when no count can be parsed.
    """
    if not quantity:
        return float(unit_price)
    m = re.search(r"[\d]+(?:\.[\d]+)?", quantity)
    if not m:
        return float(unit_price)
    try:
        count = float(m.group())
    except ValueError:
        return float(unit_price)
    # Don't multiply when the parsed number looks like a unit (e.g. '500 mL'
    # is a single 500 mL bottle, not 500 bottles).
    unit_only_markers = (
        " ml", " ul", " l ", " litre", "liter", " mg", " µg",
        " g ", "gram", " kg", " mm", " cm", " kda", "ng",
    )
    q_lower = quantity.lower()
    if any(marker in q_lower for marker in unit_only_markers):
        return float(unit_price)
    if "pack" in q_lower or "bag" in q_lower or "box" in q_lower or "kit" in q_lower:
        return float(unit_price)
    return float(unit_price) * count


_service: Optional[ProductSearchService] = None


def get_product_search() -> ProductSearchService:
    global _service
    if _service is None:
        _service = ProductSearchService()
    return _service
