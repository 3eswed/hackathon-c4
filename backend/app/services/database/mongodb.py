"""MongoDB async client — connection lifecycle managed here."""
from __future__ import annotations

import logging
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client: Optional[AsyncIOMotorClient] = None


async def connect() -> None:
    global _client
    settings = get_settings()
    _client = AsyncIOMotorClient(settings.mongo.uri)
    await _client.admin.command("ping")
    logger.info("MongoDB connected: %s", settings.mongo.uri)
    await _ensure_indexes()


async def disconnect() -> None:
    global _client
    if _client:
        _client.close()
        _client = None


def get_database() -> AsyncIOMotorDatabase:
    if _client is None:
        raise RuntimeError("MongoDB not connected. Call connect() first.")
    settings = get_settings()
    return _client[settings.mongo.database]


async def _ensure_indexes() -> None:
    db = get_database()
    settings = get_settings()

    await db[settings.mongo.col_questions].create_index(
        [("created_at", DESCENDING)]
    )
    await db[settings.mongo.col_search_results].create_index(
        [("question_id", ASCENDING)]
    )
    await db[settings.mongo.col_protocols].create_index(
        [("question_id", ASCENDING), ("created_at", DESCENDING)]
    )
    await db[settings.mongo.col_feedback].create_index(
        [("protocol_id", ASCENDING), ("created_at", DESCENDING)]
    )
    # Indexes for FeedbackService retrieval scoring
    await db[settings.mongo.col_feedback].create_index(
        [("domain", ASCENDING), ("created_at", DESCENDING)]
    )
    await db[settings.mongo.col_feedback].create_index(
        [("experiment_type", ASCENDING)]
    )
    logger.info("MongoDB indexes ensured")
