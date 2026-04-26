"""
Timeline agent node — deterministic rule-based phase generation.

Why this is rule-based, not LLM-based:
  Earlier versions called the LLM with biologist's protocol_steps as input.
  Because biologist's literature search (Tavily/arXiv/Semantic Scholar)
  returns different snippets every call, the protocol_steps drifted between
  runs, and the timeline LLM produced different week counts (6, 8, 10 wk).
  That fed into Personnel cost in the budget → budget varied too.

  This version maps `domain` → a fixed 10/12/14-week phase template, so the
  same hypothesis always yields the exact same timeline and the exact same
  budget. The phase tasks are templated from the question analysis (techniques,
  organism) for context, but week numbers never change.
"""
from __future__ import annotations

import logging
from typing import Any

from app.services.agents.state import ProtocolAgentState

logger = logging.getLogger(__name__)


# Domain → total project weeks. Substring match on lowercased domain.
DOMAIN_WEEKS: dict[str, int] = {
    "materials science": 10,
    "materials": 10,
    "physics": 10,
    "chemistry": 10,
    "engineering": 10,
    "biochemistry": 12,
    "molecular biology": 12,
    "biology": 12,
    "neuroscience": 12,
    "immunology": 12,
    "microbiology": 12,
    "pharmacology": 14,
}
DEFAULT_WEEKS = 10

ANIMAL_KEYWORDS = ("mouse", "mice", "rat", "rabbit", "zebrafish", "primate")
ANIMAL_TOTAL_WEEKS = 14


async def timeline_node(state: ProtocolAgentState) -> dict:
    """Build a deterministic phased timeline keyed off domain and organism."""
    analysis = state["question_analysis"]
    domain = (analysis.get("domain") or "").lower()
    organism = (analysis.get("organism_or_subject") or "").lower()
    techniques: list[str] = analysis.get("techniques", []) or []

    in_vivo = any(kw in organism for kw in ANIMAL_KEYWORDS)
    total_weeks = ANIMAL_TOTAL_WEEKS if in_vivo else _weeks_for_domain(domain)

    phases = _build_phases(total_weeks, in_vivo, domain, techniques, organism)
    actual_total = max((p["end_week"] for p in phases), default=total_weeks)

    return {
        "timeline_phases": phases,
        "timeline_total_weeks": actual_total,
        "completed_nodes": [*state.get("completed_nodes", []), "timeline"],
    }


def _weeks_for_domain(domain: str) -> int:
    if not domain:
        return DEFAULT_WEEKS
    for key, weeks in DOMAIN_WEEKS.items():
        if key in domain:
            return weeks
    return DEFAULT_WEEKS


def _build_phases(
    total_weeks: int,
    in_vivo: bool,
    domain: str,
    techniques: list[str],
    organism: str,
) -> list[dict[str, Any]]:
    """Produce a fixed phase split sized to total_weeks."""
    technique_summary = ", ".join(techniques[:3]) or "primary techniques"
    organism_label = organism or "samples"

    if in_vivo:
        return _phases_in_vivo(total_weeks, organism_label, technique_summary)

    if total_weeks >= 12:
        return _phases_biology(total_weeks, organism_label, technique_summary)

    return _phases_physical_science(total_weeks, technique_summary, domain)


def _phases_physical_science(
    total: int, technique_summary: str, domain: str
) -> list[dict[str, Any]]:
    """10-week template for materials science / chemistry / physics / engineering."""
    return [
        {
            "phase_number": 1,
            "name": "Setup & Procurement",
            "duration": "2 weeks",
            "start_week": 1,
            "end_week": 2,
            "tasks": [
                "Order all reagents and substrates (allow 5–7 business days for delivery)",
                "Book core-facility time for characterisation",
                "Calibrate synthesis equipment and prepare clean lab space",
            ],
            "dependencies": [],
            "deliverables": ["All materials received and QC'd", "Equipment calibrated"],
        },
        {
            "phase_number": 2,
            "name": "Synthesis & Sample Preparation",
            "duration": "3 weeks",
            "start_week": 3,
            "end_week": 5,
            "tasks": [
                f"Synthesise alternative materials following protocol steps",
                "Prepare replicates for each composition (n ≥ 3 per condition)",
                "Document batch IDs and processing parameters",
            ],
            "dependencies": [1],
            "deliverables": ["Full sample set ready for characterisation"],
        },
        {
            "phase_number": 3,
            "name": "Device Fabrication",
            "duration": "2 weeks",
            "start_week": 6,
            "end_week": 7,
            "tasks": [
                "Fabricate test devices using prepared samples",
                "Perform initial visual / structural QC",
            ],
            "dependencies": [2],
            "deliverables": ["Test devices ready for measurement"],
        },
        {
            "phase_number": 4,
            "name": "Characterisation & Testing",
            "duration": "2 weeks",
            "start_week": 8,
            "end_week": 9,
            "tasks": [
                f"Run characterisation: {technique_summary}",
                "Repeat measurements for technical replicates",
                "Cross-check results against control samples",
            ],
            "dependencies": [3],
            "deliverables": ["Complete characterisation dataset"],
        },
        {
            "phase_number": 5,
            "name": "Data Analysis & Reporting",
            "duration": "1 week",
            "start_week": 10,
            "end_week": 10,
            "tasks": [
                "Statistical analysis of performance metrics",
                "Compare against baseline / literature values",
                "Draft methods, results, and figures for manuscript",
            ],
            "dependencies": [4],
            "deliverables": ["Final dataset", "Manuscript draft"],
        },
    ]


def _phases_biology(
    total: int, organism: str, technique_summary: str
) -> list[dict[str, Any]]:
    """12-week template for biology / biochemistry / molecular biology."""
    return [
        {
            "phase_number": 1,
            "name": "Setup & Approvals",
            "duration": "3 weeks",
            "start_week": 1,
            "end_week": 3,
            "tasks": [
                "Submit / amend ethics or biosafety protocols",
                "Order reagents and consumables (5–7 business days delivery)",
                "Book core-facility time",
            ],
            "dependencies": [],
            "deliverables": ["Approvals confirmed", "All reagents received and QC'd"],
        },
        {
            "phase_number": 2,
            "name": "Treatment / Incubation Period",
            "duration": "4 weeks",
            "start_week": 4,
            "end_week": 7,
            "tasks": [
                f"Apply intervention to {organism} per protocol",
                "Monitor and record treatment-response variables",
                "Maintain consistent culture / housing conditions",
            ],
            "dependencies": [1],
            "deliverables": ["Treatment phase complete", "Daily logs filed"],
        },
        {
            "phase_number": 3,
            "name": "Sample Collection",
            "duration": "1 week",
            "start_week": 8,
            "end_week": 8,
            "tasks": [
                "Harvest samples following protocol",
                "Snap-freeze / preserve aliquots for downstream assays",
            ],
            "dependencies": [2],
            "deliverables": ["Indexed sample bank"],
        },
        {
            "phase_number": 4,
            "name": "Assay Execution",
            "duration": "2 weeks",
            "start_week": 9,
            "end_week": 10,
            "tasks": [
                f"Run assays: {technique_summary}",
                "Include technical replicates and controls",
                "QC raw data and re-run any failed assays",
            ],
            "dependencies": [3],
            "deliverables": ["Complete assay dataset"],
        },
        {
            "phase_number": 5,
            "name": "Data Analysis & Reporting",
            "duration": "2 weeks",
            "start_week": 11,
            "end_week": 12,
            "tasks": [
                "Statistical analysis with pre-registered tests",
                "Generate figures and tables",
                "Draft methods and results sections",
            ],
            "dependencies": [4],
            "deliverables": ["Final analysed dataset", "Manuscript draft"],
        },
    ]


def _phases_in_vivo(
    total: int, organism: str, technique_summary: str
) -> list[dict[str, Any]]:
    """14-week template for in-vivo animal studies."""
    return [
        {
            "phase_number": 1,
            "name": "Regulatory & Procurement",
            "duration": "3 weeks",
            "start_week": 1,
            "end_week": 3,
            "tasks": [
                "Submit IACUC / Home Office protocol amendment",
                "Order all reagents and animals",
                "Book core-facility time",
            ],
            "dependencies": [],
            "deliverables": ["Regulatory approval", "Animals and reagents on order"],
        },
        {
            "phase_number": 2,
            "name": "Animal Acclimation",
            "duration": "2 weeks",
            "start_week": 4,
            "end_week": 5,
            "tasks": [
                f"Receive and acclimate {organism}",
                "Baseline health checks and weight logging",
            ],
            "dependencies": [1],
            "deliverables": ["Animals acclimated and baseline data captured"],
        },
        {
            "phase_number": 3,
            "name": "Treatment Period",
            "duration": "4 weeks",
            "start_week": 6,
            "end_week": 9,
            "tasks": [
                "Administer intervention per protocol",
                "Daily monitoring of welfare and response variables",
            ],
            "dependencies": [2],
            "deliverables": ["Treatment complete", "In-life data captured"],
        },
        {
            "phase_number": 4,
            "name": "Sample Collection",
            "duration": "1 week",
            "start_week": 10,
            "end_week": 10,
            "tasks": [
                "Terminal endpoint procedures",
                "Tissue harvest and preservation",
            ],
            "dependencies": [3],
            "deliverables": ["Indexed tissue bank"],
        },
        {
            "phase_number": 5,
            "name": "Assay Execution",
            "duration": "2 weeks",
            "start_week": 11,
            "end_week": 12,
            "tasks": [
                f"Run assays: {technique_summary}",
                "Technical replicates with appropriate controls",
            ],
            "dependencies": [4],
            "deliverables": ["Complete assay dataset"],
        },
        {
            "phase_number": 6,
            "name": "Data Analysis & Reporting",
            "duration": "2 weeks",
            "start_week": 13,
            "end_week": 14,
            "tasks": [
                "Statistical analysis with pre-registered tests",
                "Figure generation and manuscript drafting",
            ],
            "dependencies": [5],
            "deliverables": ["Final analysed dataset", "Manuscript draft"],
        },
    ]
