"""Fuzzy / keyword-based title similarity matching."""
from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz, process

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def score_references_fuzzy(
    query: str,
    references: list[dict[str, Any]],
    *,
    title_key: str = "title",
    threshold: int | None = None,
) -> list[tuple[dict[str, Any], float]]:
    """
    Score each reference by fuzzy title similarity to the query.

    Returns list of (reference, normalized_score) sorted descending.
    """
    settings = get_settings()
    cutoff = threshold if threshold is not None else settings.search.fuzzy_threshold

    titles = [r.get(title_key, "") for r in references]
    results = process.extract(
        query,
        titles,
        scorer=fuzz.token_sort_ratio,
        limit=settings.search.fuzzy_max_candidates,
        score_cutoff=cutoff,
    )

    scored: list[tuple[dict[str, Any], float]] = []
    for match_str, score, idx in results:
        normalized = score / 100.0
        scored.append((references[idx], normalized))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


def compute_exact_match_score(title_a: str, title_b: str) -> float:
    """Return 0-1 similarity between two titles."""
    return fuzz.token_sort_ratio(title_a, title_b) / 100.0
