---
name: redis-async-cache
description: >-
  Set up a process-wide async Redis client with namespaced key helpers and TTL
  for caching in a FastAPI application. Use when caching expensive results (LLM
  responses, DB aggregations, computed reports) keyed by entity ID, with
  graceful degradation when Redis is unavailable. Keywords: Redis, caching,
  cache, async Redis, TTL, invalidation, read-through cache.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Redis Async Cache (Python / FastAPI)

## Folder layout

```
app/
├── cache/
│   └── client.py       ← singleton client + namespaced helpers
├── core/
│   └── config.py       ← REDIS_URL, cache TTLs
└── main.py             ← lifespan: open_redis / close_redis
```

---

## 1 · Config (`app/core/config.py`)

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"
    resource_cache_ttl: int = 86_400   # seconds; one TTL per logical cache (rename per resource)
```

---

## 2 · Client singleton (`app/cache/client.py`)

```python
import redis.asyncio as aioredis
from app.core.config import settings

_redis: aioredis.Redis | None = None

async def open_redis() -> None:
    global _redis
    _redis = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    await _redis.ping()          # fail fast on bad URL

async def close_redis() -> None:
    if _redis:
        await _redis.aclose()

def get_redis() -> aioredis.Redis:
    if _redis is None:
        raise RuntimeError("Redis not initialised — call open_redis() first")
    return _redis
```

---

## 3 · Register in lifespan (`app/main.py`)

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.cache.client import open_redis, close_redis

@asynccontextmanager
async def lifespan(app: FastAPI):
    await open_redis()
    yield
    await close_redis()

app = FastAPI(lifespan=lifespan)
```

---

## 4 · Namespaced key helpers (`app/cache/client.py`, continued)

Name keys as `<prefix>:<entity_id>`.  One helper trio (`get`, `set`, `invalidate`) per logical cache.

```python
from app.core.config import settings

# Replace "resource" with the entity you are caching (e.g. "summary", "report", "score")
_RESOURCE_PREFIX = "resource"

def _resource_key(entity_id: str) -> str:
    return f"{_RESOURCE_PREFIX}:{entity_id}"

async def get_cached_resource(entity_id: str) -> str | None:
    try:
        return await get_redis().get(_resource_key(entity_id))
    except Exception:
        return None          # degrade gracefully if Redis is down

async def set_cached_resource(entity_id: str, value: str) -> None:
    try:
        await get_redis().set(
            _resource_key(entity_id),
            value,
            ex=settings.resource_cache_ttl,
        )
    except Exception:
        pass

async def invalidate_resource(entity_id: str) -> None:
    try:
        await get_redis().delete(_resource_key(entity_id))
    except Exception:
        pass
```

**Key rules:**
- Wrap every Redis call in `try/except`.
- Every `SET` uses `ex=<ttl>`.
- Call `invalidate_*` when source data changes.

---

## 5 · Usage in a service

```python
from app.cache.client import get_cached_resource, set_cached_resource

async def compute_resource(entity_id: str, context: str) -> str:
    cached = await get_cached_resource(entity_id)
    if cached:
        return cached

    result = await some_expensive_call(context)   # DB query, LLM call, etc.
    await set_cached_resource(entity_id, result)
    return result
```

---

## 6 · Environment variables

| Variable | Example | Notes |
|---|---|---|
| `REDIS_URL` | `redis://redis:6379/0` | Docker: service name as host |
| `<RESOURCE>_CACHE_TTL` | `86400` | Per-cache TTL in seconds; one variable per resource type |

---

## Gotchas

- `decode_responses=True` **must** be set on `from_url()` — without it, all values returned from Redis are `bytes`, not `str`, and implicit comparisons silently fail.
- Wrap every Redis call in `try/except Exception` and degrade gracefully — Redis being unavailable must never crash the main application flow. A cache miss is always safer than a 500 error.
- Always set `ex=<ttl>` on every `SET` — never store a key without a TTL. A missing TTL means the key lives forever, Redis fills up, and `maxmemory-policy` starts evicting unpredictably.
- `aioredis.from_url` does **not** verify the connection on construction — it only fails when the first command is sent. That's why `await _redis.ping()` is called immediately in `open_redis()` to surface bad URLs at startup.

## Checklist

- [ ] `open_redis()` called in `lifespan` startup
- [ ] `close_redis()` called in `lifespan` teardown
- [ ] All Redis calls wrapped in `try/except`
- [ ] Every `SET` uses a TTL (`ex=`)
- [ ] Keys namespaced `prefix:entity_id`
- [ ] `invalidate_*` called when source data changes
- [ ] `REDIS_URL` in `.env` and overridden in `docker-compose.yml`
