---
name: background-jobs-arq
description: >-
  Implement an async background job queue with ARQ and Redis in a FastAPI app.
  Use when offloading slow tasks (LLM calls, file processing, email sending,
  report generation) out of HTTP handlers to run asynchronously, or when tasks
  need automatic retry on failure and fire-and-forget behavior. Keywords: ARQ,
  background jobs, task queue, async worker, job retry, fire-and-forget.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Background Job Queue with ARQ (FastAPI + Redis)

## Folder layout

```
app/
├── jobs/
│   ├── worker.py       ← WorkerSettings + job function definitions
│   └── enqueue.py      ← helper to enqueue jobs from routes
└── core/
    └── config.py       ← REDIS_URL (shared with cache)
```

---

## 1 · Install

```toml
# pyproject.toml
"arq>=0.26",
```

---

## 2 · Job functions (`app/jobs/worker.py`)

```python
import logging
from arq import Worker
from arq.connections import RedisSettings

from app.core.config import settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


# ── Job functions ─────────────────────────────────────────────────────────────
# Each job function receives `ctx` as its first argument (ARQ injects it).
# ctx["db"], ctx["redis"] etc. are set up in startup/shutdown hooks below.

async def process_upload(ctx: dict, item_id: str, file_bytes: bytes) -> dict:
    """Process an uploaded file. Runs in the worker process."""
    logger.info("processing upload", extra={"item_id": item_id})
    result = await do_heavy_work(file_bytes)
    logger.info("upload complete", extra={"item_id": item_id})
    return {"item_id": item_id, "result": result}


async def send_email(ctx: dict, to: str, subject: str, body: str) -> None:
    """Send an email. Fire-and-forget."""
    await email_client.send(to=to, subject=subject, body=body)


# ── Worker lifecycle ──────────────────────────────────────────────────────────

async def startup(ctx: dict) -> None:
    configure_logging()
    # Initialise resources the jobs will need
    from app.db.engine import open_db
    from app.cache.client import open_redis
    await open_db()
    await open_redis()
    logger.info("worker started")


async def shutdown(ctx: dict) -> None:
    from app.db.engine import close_db
    from app.cache.client import close_redis
    await close_redis()
    await close_db()
    logger.info("worker stopped")


# ── Worker settings ───────────────────────────────────────────────────────────

class WorkerSettings:
    functions = [process_upload, send_email]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 10           # concurrent jobs per worker process
    job_timeout = 300       # seconds before a job is considered hung
    keep_result = 3600      # seconds to keep job results in Redis
    retry_jobs = True
    max_tries = 3           # retry failed jobs up to 3 times
```

---

## 3 · Enqueue helper (`app/jobs/enqueue.py`)

```python
from arq.connections import ArqRedis, create_pool, RedisSettings
from app.core.config import settings

_pool: ArqRedis | None = None


async def get_job_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    return _pool


async def close_job_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def enqueue(function_name: str, *args, **kwargs) -> str:
    """Enqueue a job and return its job ID."""
    pool = await get_job_pool()
    job = await pool.enqueue_job(function_name, *args, **kwargs)
    return job.job_id
```

---

## 4 · Register in `app/main.py`

```python
from app.jobs.enqueue import get_job_pool, close_job_pool

@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    await open_db()
    await open_redis()
    await get_job_pool()      # warm the ARQ connection pool
    yield
    await close_job_pool()
    await close_redis()
    await close_db()
```

---

## 5 · Using in a route

```python
from fastapi import APIRouter, UploadFile
from app.jobs.enqueue import enqueue

router = APIRouter()

@router.post("/upload", status_code=202)
async def upload_file(file: UploadFile):
    data = await file.read()
    job_id = await enqueue("process_upload", item_id=file.filename, file_bytes=data)
    # Return 202 Accepted + job ID so the client can poll status
    return {"job_id": job_id, "status": "queued"}


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str):
    pool = await get_job_pool()
    job = await pool.job_result(job_id)
    if job is None:
        return {"status": "pending"}
    return {"status": job.status, "result": job.result}
```

---

## 6 · Run the worker

```bash
# Development
arq app.jobs.worker.WorkerSettings

# Docker Compose
worker:
  build:
    context: ./backend
  command: arq app.jobs.worker.WorkerSettings
  env_file: ./backend/.env
  environment:
    REDIS_URL: redis://redis:6379/0
  depends_on:
    redis:
      condition: service_healthy
```

---

## 7 · HTTP status codes for async APIs

| Response | Status | When |
|---|---|---|
| Job queued | 202 Accepted | Task accepted, result not yet available |
| Job pending | 200 with `status: pending` | Client polls, job not done |
| Job complete | 200 with `status: complete` | Result available |
| Job failed | 200 with `status: failed` | All retries exhausted |

---

## Rules

- Routes that enqueue jobs return **202 Accepted**, not 200.
- Never pass large objects (full file bytes) as job arguments if the payload exceeds ~1 MB — store in object storage and pass a reference ID instead.
- Jobs must be **idempotent** — if retried, they should not create duplicate side effects.
- Always set `job_timeout` — a hung job should not occupy a worker slot forever.

---

## Gotchas

- Job function names passed to `enqueue_job("name")` must **exactly match** the Python function name registered in `WorkerSettings.functions`. A typo causes a silent failure — the job is queued but never picked up.
- Do **not** pass large payloads (file bytes >1 MB) directly as job arguments — they are serialised into Redis. Store large files in object storage (S3, local filesystem, etc.) and pass only the reference ID as the argument.
- Job functions must be **idempotent** — ARQ retries failed jobs automatically up to `max_tries`. If your job has side effects (DB inserts, external API calls), a retry must not duplicate them.
- The ARQ worker runs in a **separate process** from the FastAPI app. It needs its own `on_startup`/`on_shutdown` hooks to initialise DB and Redis connections — it does not share the FastAPI `lifespan` context.

## Checklist

- [ ] `arq` installed
- [ ] `WorkerSettings` defines `functions`, `on_startup`, `on_shutdown`
- [ ] `max_tries` and `job_timeout` set
- [ ] Job pool opened in FastAPI `lifespan`
- [ ] Routes that enqueue return `202 Accepted` with a `job_id`
- [ ] A status endpoint exists for clients to poll job results
- [ ] Worker runs as a separate service in Docker Compose
- [ ] Large payloads stored externally — only IDs passed as job arguments
- [ ] Job functions are idempotent (safe to retry)
