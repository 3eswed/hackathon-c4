---
name: health-endpoints
description: >-
  Add /health/live, /health/ready, and /health status endpoints to a FastAPI
  service. Use when setting up Docker healthchecks, Kubernetes liveness and
  readiness probes, or when a service needs to report per-dependency status for
  database and Redis. Keywords: health check, liveness probe, readiness probe,
  kubernetes, docker healthcheck, /health, /ready, /live.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Health, Liveness & Readiness Endpoints (FastAPI)

## Endpoints

| Endpoint | Dependency checks |
|---|---|
| `GET /health/live` | None — return 200 if process responds |
| `GET /health/ready` | Required deps (DB, Redis, etc.) — return 503 if any down |
| `GET /health` | Full JSON with per-component status and latency |

---

## Folder layout

```
app/
└── api/
    └── health.py    ← all three endpoints
```

---

## 1 · Health router (`app/api/health.py`)

```python
import time
from enum import StrEnum
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db.engine import engine             # SQLAlchemy async engine
from app.cache.client import get_redis       # Redis client

router = APIRouter(prefix="/health", tags=["health"])

START_TIME = time.time()


class ComponentStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


class HealthComponent(BaseModel):
    status: ComponentStatus
    latency_ms: float | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    status: ComponentStatus
    uptime_seconds: float
    components: dict[str, HealthComponent]


# ── Liveness ─────────────────────────────────────────────────────────────────

@router.get("/live", status_code=200)
async def liveness():
    """Kubernetes liveness probe — always 200 if the process is running."""
    return {"status": "ok"}


# ── Readiness ─────────────────────────────────────────────────────────────────

@router.get("/ready", status_code=200)
async def readiness():
    """
    Kubernetes readiness probe.
    Returns 200 only when all required dependencies are reachable.
    Returns 503 if any dependency is down.
    """
    db_ok = await _check_db()
    redis_ok = await _check_redis()

    if db_ok.status == ComponentStatus.DOWN or redis_ok.status == ComponentStatus.DOWN:
        return JSONResponse(
            status_code=503,
            content={"status": "down", "components": {"db": db_ok.model_dump(), "redis": redis_ok.model_dump()}},
        )
    return {"status": "ok"}


# ── Full status ───────────────────────────────────────────────────────────────

@router.get("", response_model=HealthResponse)
async def health():
    """Full health check with per-component status and latency."""
    db = await _check_db()
    redis = await _check_redis()

    overall = ComponentStatus.OK
    if ComponentStatus.DOWN in (db.status, redis.status):
        overall = ComponentStatus.DOWN
    elif ComponentStatus.DEGRADED in (db.status, redis.status):
        overall = ComponentStatus.DEGRADED

    return HealthResponse(
        status=overall,
        uptime_seconds=round(time.time() - START_TIME, 1),
        components={"db": db, "redis": redis},
    )


# ── Checkers ──────────────────────────────────────────────────────────────────

async def _check_db() -> HealthComponent:
    start = time.monotonic()
    try:
        async with engine.connect() as conn:
            await conn.execute(__import__("sqlalchemy", fromlist=["text"]).text("SELECT 1"))
        return HealthComponent(
            status=ComponentStatus.OK,
            latency_ms=round((time.monotonic() - start) * 1000, 1),
        )
    except Exception as exc:
        return HealthComponent(status=ComponentStatus.DOWN, error=str(exc))


async def _check_redis() -> HealthComponent:
    start = time.monotonic()
    try:
        await get_redis().ping()
        return HealthComponent(
            status=ComponentStatus.OK,
            latency_ms=round((time.monotonic() - start) * 1000, 1),
        )
    except Exception as exc:
        return HealthComponent(status=ComponentStatus.DOWN, error=str(exc))
```

---

## 2 · Register in `app/main.py`

```python
from app.api.health import router as health_router

app.include_router(health_router)
```

Register the health router before auth middleware.

---

## 3 · Docker Compose healthcheck

```yaml
# docker-compose.yml
backend:
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8000/health/ready"]
    interval: 10s
    timeout: 5s
    retries: 5
    start_period: 10s    # grace period during startup
```

---

## 4 · Kubernetes probes

```yaml
# deployment.yaml
livenessProbe:
  httpGet:
    path: /health/live
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 10
  failureThreshold: 3

readinessProbe:
  httpGet:
    path: /health/ready
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 5
  failureThreshold: 3
```

---

## 5 · Example response (`GET /health`)

```json
{
  "status": "ok",
  "uptime_seconds": 3821.4,
  "components": {
    "db":    { "status": "ok",   "latency_ms": 2.1 },
    "redis": { "status": "ok",   "latency_ms": 0.4 }
  }
}
```

If Redis is down:

```json
{
  "status": "down",
  "uptime_seconds": 3821.4,
  "components": {
    "db":    { "status": "ok",  "latency_ms": 2.1 },
    "redis": { "status": "down", "error": "Connection refused" }
  }
}
```

---

## Gotchas

- `/health/live` must **never** check DB or Redis — it answers "is the process alive?". If you add a DB check to liveness, a DB outage triggers pod restarts instead of just removing the pod from the load balancer. This is the single most common probe misconfiguration.
- `/health/ready` must return `503` (not `200`) when a dependency is down — returning 200 with `{"status": "down"}` in the body defeats the purpose; load balancers check the HTTP status code, not the body.
- Health routes must be registered **outside** any authentication middleware — monitoring systems and orchestrators call them without credentials.
- The `start_period` in Docker Compose healthcheck prevents false failures during app startup (DB migrations, model loading). Without it, the container is marked unhealthy before it has finished starting.

## Checklist

- [ ] `/health/live` returns 200 with no dependency checks
- [ ] `/health/ready` returns 503 when DB or Redis is unreachable
- [ ] `/health` returns structured JSON with per-component latency
- [ ] Health router registered outside auth middleware
- [ ] Docker Compose `healthcheck` points to `/health/ready`
- [ ] `start_period` set in Docker healthcheck to avoid false failures during startup
- [ ] A `_check_*` function exists for every required external service
