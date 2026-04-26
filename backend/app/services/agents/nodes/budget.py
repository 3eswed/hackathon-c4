"""
Budget agent node — deterministic rule-based computation.

Why this is rule-based, not LLM-based:
  Earlier versions asked the LLM to invent numbers and fed it live Tavily
  web-search results, so the same hypothesis produced different totals every
  run. This version computes the budget from explicit cost rules. Same
  hypothesis → same techniques → same timeline → same budget. Always.

Why the Reagents line is decoupled from chemist output:
  The chemist's materials list is a "shopping list" (real catalog numbers,
  real supplier prices) and varies per run because Tavily product lookups
  return different prices on every call. Budgeting needs a *stable planning
  estimate*, not a live shopping total. So we use a domain-driven planning
  figure here; the Materials tab still shows the real procurement list.

All amounts are GBP (£).
"""
from __future__ import annotations

import logging

from app.services.agents.state import ProtocolAgentState

logger = logging.getLogger(__name__)


# ── Cost rules (£ GBP, UK academic averages) ─────────────────────────────────

POSTDOC_HOURLY_RATE = 40.0
HOURS_PER_WEEK = 12.0  # Fractional postdoc time on this single project

ANIMAL_PER_DIEM = 3.0
DEFAULT_ANIMAL_COUNT = 12

CORE_FACILITY_PER_SESSION = 250.0
CORE_SESSIONS_BASELINE = 4
CORE_SESSIONS_PER_TECHNIQUE = 3

EQUIPMENT_RENTAL_DEFAULT = 2500.0  # Realistic for shared characterisation kit
EQUIPMENT_COST_CAP = 2500.0  # Cap so high-equipment projects stay realistic
CONTINGENCY_PCT = 0.10

ANIMAL_KEYWORDS = ("mouse", "mice", "rat", "rabbit", "zebrafish", "fish", "primate")

CORE_TECHNIQUE_KEYWORDS = (
    "flow cytometry", "sequencing", "histology", "microscopy",
    "mass spectrometry", "elisa", "qpcr", "western blot",
)

# Deterministic per-domain "Reagents & Consumables" planning estimate (£).
# Used in place of the chemist's materials_subtotal so the budget total is
# stable across runs even when supplier price lookups fluctuate.
REAGENTS_BY_DOMAIN: dict[str, float] = {
    "materials science": 2500.0,
    "materials": 2500.0,
    "physics": 2000.0,
    "chemistry": 2000.0,
    "biochemistry": 2500.0,
    "biology": 3000.0,
    "molecular biology": 3000.0,
    "neuroscience": 3000.0,
    "pharmacology": 2800.0,
    "immunology": 3000.0,
    "microbiology": 2500.0,
    "engineering": 2200.0,
}
REAGENTS_DEFAULT = 2500.0

# Fixed equipment-rental costs by technique (£).
EQUIPMENT_BY_TECHNIQUE: dict[str, float] = {
    "sequencing": 3000.0,
    "flow cytometry": 2000.0,
    "mass spectrometry": 4000.0,
    "confocal microscopy": 2000.0,
    "microscopy": 1500.0,
    "thermocycler": 800.0,
    "pcr": 800.0,
    "qpcr": 800.0,
    "elisa": 600.0,
    "western blot": 700.0,
    "spectrophotometer": 600.0,
    "hplc": 1800.0,
    "xrd": 1200.0,
    "sem": 1500.0,
    "afm": 1500.0,
    "solar simulator": 1500.0,
    "spin coater": 800.0,
    "uv-vis": 600.0,
}


async def budget_node(state: ProtocolAgentState) -> dict:
    """Compute a deterministic budget from domain, techniques, and timeline."""
    analysis = state["question_analysis"]
    techniques = analysis.get("techniques", []) or []
    organism = (analysis.get("organism_or_subject") or "").lower()
    domain = (analysis.get("domain") or "").lower()

    timeline_weeks = state.get("timeline_total_weeks") or _estimate_weeks_from_steps(state)

    materials_subtotal = round(
        sum(m.get("total_price", 0) or 0 for m in state.get("materials", [])), 2
    )

    lines: list[dict] = []

    # 1. Reagents & Consumables — deterministic planning estimate by domain.
    #    The Materials tab still shows the real shopping list.
    reagents_estimate = _reagents_for_domain(domain)
    lines.append({
        "category": "Reagents & Consumables",
        "description": "Reagents & consumables planning estimate",
        "quantity": 1.0,
        "unit": "lot",
        "unit_cost": reagents_estimate,
        "total_cost": reagents_estimate,
        "notes": (
            f"Planning estimate for {domain or 'this domain'}. "
            f"Materials tab shows the actual procurement list "
            f"(real subtotal £{materials_subtotal:,.2f})."
        ),
        "requirement": "must",
    })

    # 2. Animals / Cell Lines (only when an animal model is in scope)
    if any(kw in organism for kw in ANIMAL_KEYWORDS):
        n_animals = DEFAULT_ANIMAL_COUNT
        days = max(timeline_weeks, 4) * 7
        animal_cost = round(n_animals * days * ANIMAL_PER_DIEM, 2)
        lines.append({
            "category": "Animals/Cell Lines",
            "description": f"{n_animals} animals × {days} days housing",
            "quantity": float(n_animals),
            "unit": "animal-days",
            "unit_cost": ANIMAL_PER_DIEM,
            "total_cost": animal_cost,
            "notes": f"£{ANIMAL_PER_DIEM:.2f}/day per-diem (UK academic facility average)",
            "requirement": "must",
        })

    # 3. Personnel — postdoc, scaled by timeline
    hours = round(max(timeline_weeks, 1) * HOURS_PER_WEEK, 1)
    personnel_cost = round(hours * POSTDOC_HOURLY_RATE, 2)
    lines.append({
        "category": "Personnel",
        "description": f"Postdoc {hours:.0f} hrs ({timeline_weeks} wk × {HOURS_PER_WEEK:.0f} hrs/wk)",
        "quantity": hours,
        "unit": "hours",
        "unit_cost": POSTDOC_HOURLY_RATE,
        "total_cost": personnel_cost,
        "notes": f"Postdoc rate £{POSTDOC_HOURLY_RATE:.0f}/hr (fractional time on project)",
        "requirement": "must",
    })

    # 4. Core Facilities — based on technique count
    n_core_techniques = sum(
        1 for t in techniques
        if any(kw in t.lower() for kw in CORE_TECHNIQUE_KEYWORDS)
    )
    n_sessions = max(
        CORE_SESSIONS_BASELINE,
        n_core_techniques * CORE_SESSIONS_PER_TECHNIQUE,
    )
    core_cost = round(n_sessions * CORE_FACILITY_PER_SESSION, 2)
    lines.append({
        "category": "Core Facilities",
        "description": f"{n_sessions} core-facility sessions",
        "quantity": float(n_sessions),
        "unit": "session",
        "unit_cost": CORE_FACILITY_PER_SESSION,
        "total_cost": core_cost,
        "notes": f"£{CORE_FACILITY_PER_SESSION:.0f}/session standard booking rate",
        # Core-facility access is usually pay-per-use and required for the
        # techniques selected, so default ON.
        "requirement": "must",
    })

    # 5. Equipment — deterministic lookup by technique, capped for sanity.
    # Equipment is opt-in by default: most labs already own the listed
    # instruments, so we exclude this line from the total unless the
    # scientist explicitly opts in from the UI.
    equipment_cost = min(_equipment_cost(techniques), EQUIPMENT_COST_CAP)
    lines.append({
        "category": "Equipment",
        "description": "Equipment rental / amortised use",
        "quantity": 1.0,
        "unit": "lot",
        "unit_cost": equipment_cost,
        "total_cost": equipment_cost,
        "notes": "Rental for short studies; amortised for longer ones — most labs already own this kit.",
        "requirement": "optional",
    })

    # 6. Contingency — 10% of subtotal of all preceding lines
    subtotal = round(sum(l["total_cost"] for l in lines), 2)
    contingency = round(subtotal * CONTINGENCY_PCT, 2)
    lines.append({
        "category": "Contingency",
        "description": "10% reserve for repeat experiments and unexpected costs",
        "quantity": 1.0,
        "unit": "lot",
        "unit_cost": contingency,
        "total_cost": contingency,
        "notes": "Standard 10% buffer on subtotal",
        # Best practice but a reserve, not a hard cost — mark optional so the
        # scientist can present a leaner number if their funder requires it.
        "requirement": "optional",
    })

    total = round(sum(l["total_cost"] for l in lines), 2)

    return {
        "budget_lines": lines,
        "budget_total": total,
        "completed_nodes": [*state.get("completed_nodes", []), "budget"],
    }


def _reagents_for_domain(domain: str) -> float:
    """Return the planning estimate for the given domain (case-insensitive substring match)."""
    if not domain:
        return REAGENTS_DEFAULT
    for key, value in REAGENTS_BY_DOMAIN.items():
        if key in domain:
            return value
    return REAGENTS_DEFAULT


def _equipment_cost(techniques: list[str]) -> float:
    """Sum of fixed rentals for matched techniques; default rental otherwise."""
    matched: set[str] = set()
    for t in techniques:
        tl = t.lower()
        for kw in EQUIPMENT_BY_TECHNIQUE:
            if kw in tl and kw not in matched:
                matched.add(kw)
    total = round(sum(EQUIPMENT_BY_TECHNIQUE[k] for k in matched), 2)
    return total or EQUIPMENT_RENTAL_DEFAULT


def _estimate_weeks_from_steps(state: ProtocolAgentState) -> int:
    """Fallback if timeline hasn't run yet — coarse weeks from step durations."""
    weeks = 0
    for s in state.get("protocol_steps", []):
        d = (s.get("duration") or "").lower()
        digits = "".join(c for c in d if c.isdigit())
        if not digits:
            continue
        try:
            n = int(digits)
        except ValueError:
            continue
        if "week" in d:
            weeks += n
        elif "day" in d:
            weeks += max(1, n // 7)
        elif "month" in d:
            weeks += n * 4
    return max(weeks, 8)
