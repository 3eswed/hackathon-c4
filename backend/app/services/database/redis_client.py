"""Redis async client for fast search result caching."""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

import redis.asyncio as aioredis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_redis: Optional[aioredis.Redis] = None


async def connect() -> None:
    global _redis
    settings = get_settings()
    _redis = aioredis.from_url(settings.redis.url, decode_responses=True)
    await _redis.ping()
    logger.info("Redis connected: %s", settings.redis.url)


async def disconnect() -> None:
    global _redis
    if _redis:
        await _redis.close()
        _redis = None


def get_redis() -> aioredis.Redis:
    if _redis is None:
        raise RuntimeError("Redis not connected. Call connect() first.")
    return _redis


class CacheService:
    """High-level cache operations with JSON serialisation."""

    def __init__(self, prefix: str = "sciprotocol") -> None:
        self._prefix = prefix

    def _key(self, *parts: str) -> str:
        return f"{self._prefix}:" + ":".join(parts)

    async def get(self, *key_parts: str) -> Optional[Any]:
        try:
            redis = get_redis()
            raw = await redis.get(self._key(*key_parts))
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Cache GET failed: %s", exc)
            return None

    async def set(self, *key_parts_and_value: Any, ttl: Optional[int] = None) -> None:
        *key_parts, value = key_parts_and_value
        settings = get_settings()
        try:
            redis = get_redis()
            await redis.setex(
                self._key(*[str(k) for k in key_parts]),
                ttl or settings.redis.ttl_seconds,
                json.dumps(value, default=str),
            )
        except Exception as exc:
            logger.warning("Cache SET failed: %s", exc)

    async def delete(self, *key_parts: str) -> None:
        try:
            redis = get_redis()
            await redis.delete(self._key(*key_parts))
        except Exception as exc:
            logger.warning("Cache DELETE failed: %s", exc)


_cache_service: Optional[CacheService] = None


def get_cache() -> CacheService:
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service
