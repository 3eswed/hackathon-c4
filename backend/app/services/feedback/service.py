"""
FeedbackService — the self-improving loop.

Responsibilities:
  1. store()    — persist a scientist correction with rich metadata tags so it
                  can be matched to future similar experiments.
  2. retrieve() — find the most relevant past corrections for a new experiment
                  by scoring domain + technique + subdomain overlap.
  3. format_for_agent() — render corrections as concrete before/after few-shot
                  examples that the LLM can directly learn from.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class FeedbackService:
    """Single-responsibility service for the scientist feedback learning loop."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self._db = db
        self._col = db[get_settings().mongo.col_feedback]

    # ── Storage ──────────────────────────────────────────────────────────────

    async def store(
        self,
        *,
        protocol_id: str,
        question_id: str,
        section: str,
        original_value: Any,
        new_value: Any,
        reason: str,
        rating: Optional[int],
        question_analysis: dict[str, Any],
    ) -> str:
        """
        Persist a scientist correction with full metadata for future retrieval.

        Tags stored alongside the correction:
          - domain / subdomain          for broad matching
          - techniques / keywords       for fine-grained similarity scoring
          - experiment_type             derived composite tag
          - rating                      quality signal (1–5)
        """
        analysis = question_analysis or {}
        techniques = analysis.get("techniques", [])
        keywords = analysis.get("keywords", [])
        domain = analysis.get("domain", "")
        subdomain = analysis.get("subdomain", "")

        doc = {
            # Linkage
            "protocol_id": protocol_id,
            "question_id": question_id,
            # What changed
            "section": section,
            "original_value": _truncate_value(original_value),
            "new_value": _truncate_value(new_value),
            "reason": reason,
            "rating": rating,
            # Experiment metadata — used for retrieval matching
            "domain": domain,
            "subdomain": subdomain,
            "techniques": techniques,
            "keywords": keywords,
            "experiment_type": _make_experiment_type(domain, subdomain, techniques),
            # Temporal
            "created_at": datetime.utcnow(),
        }
        result = await self._col.insert_one(doc)
        logger.info(
            "Stored feedback %s for protocol %s section=%s domain=%s",
            result.inserted_id, protocol_id, section, domain,
        )
        return str(result.inserted_id)

    # ── Retrieval ─────────────────────────────────────────────────────────────

    async def retrieve_for_generation(
        self,
        question_analysis: dict[str, Any],
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        """
        Retrieve the most relevant past corrections for a new protocol generation.

        Matching strategy (scored, best-match first):
          1. Same domain           (+3 points)
          2. Same subdomain        (+2 points)
          3. Technique overlap     (+1 point each, up to 3)
          4. Keyword overlap       (+0.5 each, up to 2)

        Returns the top `limit` entries sorted by relevance score descending.
        """
        domain = question_analysis.get("domain", "")
        subdomain = question_analysis.get("subdomain", "")
        techniques = set(t.lower() for t in question_analysis.get("techniques", []))
        keywords = set(k.lower() for k in question_analysis.get("keywords", []))

        # Pull candidate feedback (broader than final limit so we can score)
        query: dict[str, Any] = {}
        if domain:
            query["domain"] = domain  # index hit — only same domain candidates

        cursor = self._col.find(query).sort("created_at", -1).limit(limit * 5)
        candidates = await cursor.to_list(length=limit * 5)

        if not candidates:
            return []

        # Score each candidate
        scored: list[tuple[dict, float]] = []
        for doc in candidates:
            score = 0.0
            if doc.get("domain", "").lower() == domain.lower():
                score += 3.0
            if doc.get("subdomain", "").lower() == subdomain.lower() and subdomain:
                score += 2.0
            doc_techniques = set(t.lower() for t in doc.get("techniques", []))
            score += min(3.0, len(techniques & doc_techniques))
            doc_keywords = set(k.lower() for k in doc.get("keywords", []))
            score += min(2.0, len(keywords & doc_keywords) * 0.5)
            # Boost highly-rated corrections
            if doc.get("rating") and doc["rating"] >= 4:
                score += 0.5
            if score > 0:
                scored.append((doc, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return [doc for doc, _ in scored[:limit]]

    # ── Formatting ────────────────────────────────────────────────────────────

    def format_for_agent(
        self,
        section: str,
        feedback_entries: list[dict[str, Any]],
        max_examples: int = 5,
    ) -> str:
        """
        Format feedback as concrete before/after few-shot examples.

        Example output injected into agent prompts:

          === SCIENTIST CORRECTIONS (self-improving loop — apply these) ===
          [protocol] Rating: 3/5
          BEFORE: "Administer 100 mg/kg by i.p. injection"
          AFTER:  "Administer 150 mg/kg by oral gavage — i.p. route bypasses gut barrier"
          LESSON: Dose and route both matter for gut permeability experiments.

          [budget] Rating: 2/5
          BEFORE: "IACUC approval: 2 weeks"
          LESSON: IACUC typically takes 6–8 weeks at most institutions.
        """
        relevant = [
            f for f in feedback_entries
            if f.get("section") == section and f.get("reason", "").strip()
        ][:max_examples]

        if not relevant:
            return ""

        lines = [f"=== SCIENTIST CORRECTIONS FOR [{section.upper()}] — incorporate these ==="]
        for f in relevant:
            rating_str = f"Rating: {f['rating']}/5" if f.get("rating") else "No rating"
            lines.append(f"\n[{f.get('section', section)}] {rating_str}")

            orig = _value_summary(f.get("original_value"))
            new = _value_summary(f.get("new_value"))

            if orig:
                lines.append(f"  BEFORE: {orig}")
            if new and new != orig:
                lines.append(f"  AFTER:  {new}")
            if f.get("reason"):
                lines.append(f"  LESSON: {f['reason']}")

        return "\n".join(lines)

    def format_all_sections(
        self,
        feedback_entries: list[dict[str, Any]],
    ) -> dict[str, str]:
        """Return a dict of section -> formatted prompt string."""
        sections = ["protocol", "materials", "budget", "timeline", "validation"]
        return {
            s: self.format_for_agent(s, feedback_entries)
            for s in sections
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_experiment_type(domain: str, subdomain: str, techniques: list[str]) -> str:
    parts = [p for p in [domain, subdomain, *techniques[:2]] if p]
    return " | ".join(parts)


def _truncate_value(value: Any, max_chars: int = 2000) -> Any:
    """Truncate large values to avoid bloating MongoDB documents."""
    if isinstance(value, str):
        return value[:max_chars]
    if isinstance(value, (dict, list)):
        serialised = json.dumps(value, default=str)
        if len(serialised) > max_chars:
            return serialised[:max_chars] + "…"
        return value
    return value


def _value_summary(value: Any, max_chars: int = 200) -> str:
    """Produce a short human-readable summary of a before/after value."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value[:max_chars]
    if isinstance(value, list):
        if not value:
            return ""
        # Show first item summary
        first = value[0]
        if isinstance(first, dict):
            # e.g. budget line: description + total_cost
            parts = []
            for k in ("description", "name", "title", "step_number"):
                if first.get(k):
                    parts.append(str(first[k]))
                    break
            summary = ", ".join(parts) if parts else json.dumps(first)[:100]
            suffix = f" (+ {len(value)-1} more)" if len(value) > 1 else ""
            return summary + suffix
        return str(first)[:max_chars]
    if isinstance(value, dict):
        return json.dumps(value, default=str)[:max_chars]
    return str(value)[:max_chars]
