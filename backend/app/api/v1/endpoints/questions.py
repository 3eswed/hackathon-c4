"""Phase 1: Scientific question submission and analysis."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.core.config import get_settings
from app.schemas.question import QuestionAnalysis, QuestionCreate, QuestionResponse
from app.services.database.mongodb import get_database
from app.services.llm.service import LLMService, get_llm_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/questions", tags=["Phase 1 - Question Analysis"])

_llm = get_llm_service()
_analysis_config = LLMService.load_prompt_config("question_analysis.yaml")


@router.post(
    "",
    response_model=QuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a scientific hypothesis for analysis",
)
async def create_question(
    body: QuestionCreate,
    background_tasks: BackgroundTasks,
) -> QuestionResponse:
    db = get_database()
    settings = get_settings()
    now = datetime.utcnow()

    doc: dict[str, Any] = {
        "text": body.text,
        "status": "analyzing",
        "created_at": now,
        "updated_at": now,
    }
    result = await db[settings.mongo.col_questions].insert_one(doc)
    question_id = str(result.inserted_id)

    background_tasks.add_task(_analyze_and_store, question_id, body.text)

    # Return a placeholder while analysis runs
    return QuestionResponse(
        id=question_id,
        text=body.text,
        analysis=QuestionAnalysis(
            domain="Analyzing...",
            subdomain="",
            intervention="",
            measurement="",
            expected_outcome="",
            complexity_score=0.0,
        ),
        status="analyzing",
        created_at=now,
        updated_at=now,
    )


@router.get(
    "/{question_id}",
    response_model=QuestionResponse,
    summary="Get question analysis result",
)
async def get_question(question_id: str) -> QuestionResponse:
    db = get_database()
    settings = get_settings()

    try:
        oid = ObjectId(question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question ID")

    doc = await db[settings.mongo.col_questions].find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Question not found")

    return _doc_to_response(doc)


@router.get(
    "",
    response_model=list[QuestionResponse],
    summary="List recent questions",
)
async def list_questions(skip: int = 0, limit: int = 20) -> list[QuestionResponse]:
    db = get_database()
    settings = get_settings()

    cursor = (
        db[settings.mongo.col_questions]
        .find()
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
    )
    docs = await cursor.to_list(length=limit)
    return [_doc_to_response(d) for d in docs]


async def _analyze_and_store(question_id: str, text: str) -> None:
    db = get_database()
    settings = get_settings()

    try:
        analysis = await _llm.call(
            _analysis_config,
            text=text,
            response_model=QuestionAnalysis,
        )

        await db[settings.mongo.col_questions].update_one(
            {"_id": ObjectId(question_id)},
            {
                "$set": {
                    "analysis": analysis.model_dump(),
                    "status": "analyzed",
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        logger.info("Question %s analyzed successfully", question_id)
    except Exception as exc:
        logger.error("Question analysis failed for %s: %s", question_id, exc)
        await db[settings.mongo.col_questions].update_one(
            {"_id": ObjectId(question_id)},
            {"$set": {"status": "error", "error": str(exc), "updated_at": datetime.utcnow()}},
        )


def _doc_to_response(doc: dict[str, Any]) -> QuestionResponse:
    analysis_data = doc.get("analysis") or {}
    try:
        analysis = QuestionAnalysis.model_validate(analysis_data)
    except Exception:
        analysis = QuestionAnalysis(
            domain=analysis_data.get("domain", ""),
            subdomain=analysis_data.get("subdomain", ""),
            intervention=analysis_data.get("intervention", ""),
            measurement=analysis_data.get("measurement", ""),
            expected_outcome=analysis_data.get("expected_outcome", ""),
            complexity_score=analysis_data.get("complexity_score", 0.0),
        )

    return QuestionResponse(
        id=str(doc["_id"]),
        text=doc["text"],
        analysis=analysis,
        status=doc.get("status", "analyzed"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )
