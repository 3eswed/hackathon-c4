"""Phase 3: Protocol generation, retrieval, editing, and feedback."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.core.config import get_settings
from app.schemas.protocol import (
    FeedbackEntry,
    ProtocolGenerate,
    ProtocolListItem,
    ProtocolResponse,
    ProtocolStepUpdate,
    ProtocolUpdateSection,
)
from app.services.agents.graph import run_protocol_generation
from app.services.database.mongodb import get_database
from app.services.feedback.service import FeedbackService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/protocols", tags=["Phase 3 - Protocol Generation"])


@router.post(
    "/generate",
    response_model=ProtocolResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger protocol generation via multi-agent pipeline",
)
async def generate_protocol(
    body: ProtocolGenerate,
    background_tasks: BackgroundTasks,
) -> ProtocolResponse:
    db = get_database()
    settings = get_settings()

    # Validate question exists and is analyzed
    try:
        q_oid = ObjectId(body.question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question_id")

    question_doc = await db[settings.mongo.col_questions].find_one({"_id": q_oid})
    if not question_doc:
        raise HTTPException(status_code=404, detail="Question not found")
    if question_doc.get("status") != "analyzed":
        raise HTTPException(status_code=409, detail="Question analysis not yet complete")

    now = datetime.utcnow()
    doc: dict[str, Any] = {
        "question_id": body.question_id,
        "search_result_id": body.search_result_id,
        "status": "generating",
        "domain": question_doc.get("analysis", {}).get("domain"),
        "feedback_history": [],
        "created_at": now,
        "updated_at": now,
    }
    result = await db[settings.mongo.col_protocols].insert_one(doc)
    protocol_id = str(result.inserted_id)

    background_tasks.add_task(
        _run_generation,
        protocol_id=protocol_id,
        question_doc=question_doc,
        search_result_id=body.search_result_id,
    )

    return ProtocolResponse(
        id=protocol_id,
        question_id=body.question_id,
        search_result_id=body.search_result_id,
        status="generating",
        domain=question_doc.get("analysis", {}).get("domain"),
        created_at=now,
        updated_at=now,
    )


@router.get(
    "/{protocol_id}",
    response_model=ProtocolResponse,
    summary="Get a protocol by ID",
)
async def get_protocol(protocol_id: str) -> ProtocolResponse:
    db = get_database()
    settings = get_settings()

    try:
        oid = ObjectId(protocol_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid protocol ID")

    doc = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Protocol not found")

    return _doc_to_response(doc)


@router.get(
    "",
    response_model=list[ProtocolListItem],
    summary="List protocols for a question",
)
async def list_protocols(
    question_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 20,
) -> list[ProtocolListItem]:
    db = get_database()
    settings = get_settings()

    query: dict[str, Any] = {}
    if question_id:
        query["question_id"] = question_id

    cursor = (
        db[settings.mongo.col_protocols]
        .find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
    )
    docs = await cursor.to_list(length=limit)
    return [_doc_to_list_item(d) for d in docs]


@router.patch(
    "/{protocol_id}/section",
    response_model=ProtocolResponse,
    summary="Update a section of the protocol with change tracking",
)
async def update_section(
    protocol_id: str,
    body: ProtocolUpdateSection,
) -> ProtocolResponse:
    db = get_database()
    settings = get_settings()

    try:
        oid = ObjectId(protocol_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid protocol ID")

    existing = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Protocol not found")

    # Load the question analysis for rich feedback tagging
    question_analysis: dict = {}
    q_id = existing.get("question_id")
    if q_id:
        try:
            q_doc = await db[settings.mongo.col_questions].find_one(
                {"_id": ObjectId(q_id)}
            )
            if q_doc:
                question_analysis = q_doc.get("analysis") or {}
        except Exception:
            pass

    original_value = existing.get(body.section)
    data_changed = body.data is not None and body.data != original_value

    feedback_entry = FeedbackEntry(
        section=body.section,
        original_value=original_value,
        new_value=body.data,
        reason=body.change_reason,
        rating=body.rating,
    )

    now = datetime.utcnow()
    set_ops: dict[str, Any] = {"updated_at": now}

    # Persist the corrected section data to the protocol document so the next
    # GET shows the scientist's edits (not just the original AI output).
    # When the user only annotated/rated without changing data, skip the $set
    # for the section to keep the document untouched.
    if data_changed:
        set_ops[body.section] = body.data
        if body.section == "budget" and isinstance(body.data, list):
            try:
                set_ops["budget_total"] = float(
                    sum(float(line.get("total_cost", 0) or 0) for line in body.data)
                )
            except (TypeError, ValueError):
                pass
        elif body.section == "timeline" and isinstance(body.data, list):
            try:
                set_ops["timeline_total_weeks"] = max(
                    (int(p.get("end_week", 0) or 0) for p in body.data),
                    default=0,
                )
            except (TypeError, ValueError):
                pass

    await db[settings.mongo.col_protocols].update_one(
        {"_id": oid},
        {
            "$set": set_ops,
            "$push": {"feedback_history": feedback_entry.model_dump(mode="json")},
        },
    )

    # Persist via FeedbackService — stores with domain, subdomain, techniques,
    # keywords, experiment_type for smarter future retrieval
    feedback_svc = FeedbackService(db)
    await feedback_svc.store(
        protocol_id=protocol_id,
        question_id=existing.get("question_id", ""),
        section=body.section,
        original_value=original_value,
        new_value=body.data,
        reason=body.change_reason,
        rating=body.rating,
        question_analysis=question_analysis,
    )

    updated = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    return _doc_to_response(updated)  # type: ignore[arg-type]


@router.patch(
    "/{protocol_id}/step/{step_number}",
    response_model=ProtocolResponse,
    summary="Edit a single protocol step (scientist correction → feedback loop)",
)
async def update_step(
    protocol_id: str,
    step_number: int,
    body: ProtocolStepUpdate,
) -> ProtocolResponse:
    """
    Patch one step inside `protocol.steps`. The diff (original step ↔ edited
    step) is recorded both in the protocol's `feedback_history` and in the
    `feedback` collection via `FeedbackService`, so the same lesson is
    automatically injected into future agent prompts (see
    `FeedbackService.format_for_agent` and the biologist node's
    `formatted_feedback["protocol"]` slot).
    """
    db = get_database()
    settings = get_settings()

    try:
        oid = ObjectId(protocol_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid protocol ID")

    existing = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Protocol not found")

    protocol_section = existing.get("protocol") or {}
    steps: list[dict[str, Any]] = list(protocol_section.get("steps") or [])

    # Locate the target step by its `step_number` (NOT by list index — the
    # numbers are stable across regenerations even if step ordering changes).
    target_idx = next(
        (i for i, s in enumerate(steps) if int(s.get("step_number", -1)) == step_number),
        None,
    )
    if target_idx is None:
        raise HTTPException(
            status_code=404,
            detail=f"Step {step_number} not found in protocol {protocol_id}",
        )

    original_step = dict(steps[target_idx])

    # Apply only the fields the scientist actually sent. Anything left as
    # None on the request body inherits the original value, so the editor
    # can be partial without losing data.
    patch = body.model_dump(exclude_none=True, exclude={"change_reason", "rating"})
    if not patch:
        raise HTTPException(
            status_code=400,
            detail="No editable fields provided — nothing to update.",
        )

    new_step = {**original_step, **patch}
    if new_step == original_step:
        raise HTTPException(
            status_code=400,
            detail="Edited step is identical to the original.",
        )

    steps[target_idx] = new_step
    protocol_section["steps"] = steps

    # Load question analysis so the feedback entry inherits the right tags
    # for future retrieval (domain / techniques / keywords).
    question_analysis: dict = {}
    q_id = existing.get("question_id")
    if q_id:
        try:
            q_doc = await db[settings.mongo.col_questions].find_one(
                {"_id": ObjectId(q_id)}
            )
            if q_doc:
                question_analysis = q_doc.get("analysis") or {}
        except Exception:
            pass

    feedback_entry = FeedbackEntry(
        section="protocol",
        original_value=original_step,
        new_value=new_step,
        reason=body.change_reason,
        rating=body.rating,
    )

    now = datetime.utcnow()
    await db[settings.mongo.col_protocols].update_one(
        {"_id": oid},
        {
            "$set": {"protocol": protocol_section, "updated_at": now},
            "$push": {"feedback_history": feedback_entry.model_dump(mode="json")},
        },
    )

    # Persist via FeedbackService — stores per-step BEFORE/AFTER tagged with
    # domain + techniques + keywords so the next protocol generation sees this
    # correction as a few-shot example in the biologist agent's prompt.
    feedback_svc = FeedbackService(db)
    await feedback_svc.store(
        protocol_id=protocol_id,
        question_id=existing.get("question_id", ""),
        section="protocol",
        original_value=original_step,
        new_value=new_step,
        reason=body.change_reason,
        rating=body.rating,
        question_analysis=question_analysis,
    )

    updated = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    return _doc_to_response(updated)  # type: ignore[arg-type]


@router.get(
    "/{protocol_id}/feedback",
    response_model=list[FeedbackEntry],
    summary="Get full change history for a protocol",
)
async def get_feedback_history(protocol_id: str) -> list[FeedbackEntry]:
    db = get_database()
    settings = get_settings()

    try:
        oid = ObjectId(protocol_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid protocol ID")

    doc = await db[settings.mongo.col_protocols].find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Protocol not found")

    return [FeedbackEntry(**f) for f in doc.get("feedback_history", [])]


async def _run_generation(
    protocol_id: str,
    question_doc: dict[str, Any],
    search_result_id: Optional[str],
) -> None:
    db = get_database()
    settings = get_settings()

    try:
        # Load search results if available
        search_results: list[dict[str, Any]] = []
        novelty_signal = "not_found"

        if search_result_id:
            try:
                sr_doc = await db[settings.mongo.col_search_results].find_one(
                    {"_id": ObjectId(search_result_id)}
                )
                if sr_doc:
                    search_results = sr_doc.get("references", [])
                    novelty_signal = sr_doc.get("novelty_signal", "not_found")
            except Exception as exc:
                logger.warning("Could not load search results: %s", exc)

        # Retrieve relevant past corrections via FeedbackService
        # (scored by domain + subdomain + technique + keyword overlap)
        analysis = question_doc.get("analysis", {})
        feedback_svc = FeedbackService(db)
        existing_feedback = await feedback_svc.retrieve_for_generation(
            question_analysis=analysis,
            limit=20,
        )

        # Pre-format per-section few-shot examples for the agents
        formatted_feedback = feedback_svc.format_all_sections(existing_feedback)
        logger.info(
            "Loaded %d relevant feedback entries for protocol %s",
            len(existing_feedback), protocol_id,
        )

        # Run the multi-agent graph
        final_state = await run_protocol_generation(
            question_text=question_doc["text"],
            question_analysis=analysis,
            search_results=search_results,
            novelty_signal=novelty_signal,
            existing_feedback=existing_feedback,
            formatted_feedback=formatted_feedback,
        )

        now = datetime.utcnow()
        update: dict[str, Any] = {
            "status": "ready",
            "overview": final_state.get("overview", ""),
            "hypothesis_restatement": final_state.get("hypothesis_restatement", ""),
            "protocol": {
                "steps": final_state.get("protocol_steps", []),
                "safety_precautions": final_state.get("safety_precautions", []),
                "references_used": final_state.get("protocol_references", []),
            },
            "materials": final_state.get("materials", []),
            "budget": final_state.get("budget_lines", []),
            "budget_total": final_state.get("budget_total", 0.0),
            "timeline": final_state.get("timeline_phases", []),
            "timeline_total_weeks": final_state.get("timeline_total_weeks", 0),
            "validation": final_state.get("validation_metrics", []),
            "agent_reasoning": final_state.get("agent_reasoning", ""),
            "updated_at": now,
        }

        if final_state.get("errors"):
            update["status"] = "ready"
            update["agent_errors"] = final_state["errors"]

        await db[settings.mongo.col_protocols].update_one(
            {"_id": ObjectId(protocol_id)},
            {"$set": update},
        )
        logger.info("Protocol %s generated successfully", protocol_id)

    except Exception as exc:
        logger.error("Protocol generation failed for %s: %s", protocol_id, exc)
        await db[settings.mongo.col_protocols].update_one(
            {"_id": ObjectId(protocol_id)},
            {"$set": {"status": "error", "error": str(exc), "updated_at": datetime.utcnow()}},
        )


def _doc_to_response(doc: dict[str, Any]) -> ProtocolResponse:
    from app.schemas.protocol import (
        BudgetLine,
        MaterialItem,
        ProtocolSection,
        ProtocolStep,
        TimelinePhase,
        ValidationMetric,
    )

    protocol_section = None
    if doc.get("protocol"):
        p = doc["protocol"]
        protocol_section = ProtocolSection(
            steps=[ProtocolStep(**s) for s in p.get("steps", [])],
            safety_precautions=p.get("safety_precautions", []),
            references_used=p.get("references_used", []),
        )

    return ProtocolResponse(
        id=str(doc["_id"]),
        question_id=doc["question_id"],
        search_result_id=doc.get("search_result_id"),
        status=doc.get("status", "generating"),
        overview=doc.get("overview"),
        hypothesis_restatement=doc.get("hypothesis_restatement"),
        protocol=protocol_section,
        materials=[MaterialItem(**m) for m in doc.get("materials", [])],
        budget=[BudgetLine(**b) for b in doc.get("budget", [])],
        budget_total=doc.get("budget_total"),
        timeline=[TimelinePhase(**t) for t in doc.get("timeline", [])],
        timeline_total_weeks=doc.get("timeline_total_weeks"),
        validation=[ValidationMetric(**v) for v in doc.get("validation", [])],
        domain=doc.get("domain"),
        feedback_history=[FeedbackEntry(**f) for f in doc.get("feedback_history", [])],
        agent_reasoning=doc.get("agent_reasoning"),
        agent_errors=doc.get("agent_errors"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _doc_to_list_item(doc: dict[str, Any]) -> ProtocolListItem:
    return ProtocolListItem(
        id=str(doc["_id"]),
        question_id=doc["question_id"],
        status=doc.get("status", "generating"),
        overview=doc.get("overview"),
        domain=doc.get("domain"),
        budget_total=doc.get("budget_total"),
        timeline_total_weeks=doc.get("timeline_total_weeks"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )
