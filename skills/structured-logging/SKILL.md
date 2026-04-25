---
name: structured-logging
description: >-
  Set up JSON-structured logging with per-request correlation IDs for a FastAPI
  application. Use when building a new Python backend, adding request tracing, or
  when logs need to be machine-readable and queryable in Datadog, Loki,
  CloudWatch, or any log platform. Keywords: logging, json logs, request_id,
  correlation id, structured logs, tracing.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Structured Logging + Correlation IDs (FastAPI)

## Folder layout

```
app/
├── core/
│   ├── config.py       ← LOG_LEVEL setting
│   └── logging.py      ← JSON formatter + logger factory
└── middleware/
    └── correlation.py  ← request_id middleware
```

---

## 1 · Dependencies

```toml
# pyproject.toml
"python-json-logger>=2.0",
```

---

## 2 · JSON formatter (`app/core/logging.py`)

```python
import logging
import sys
from pythonjsonlogger import jsonlogger
from app.core.config import settings


def configure_logging() -> None:
    """Set up JSON logging for the entire application."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level.upper())


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Call at module level: logger = get_logger(__name__)"""
    return logging.getLogger(name)
```

Call `configure_logging()` once, at the very start of `lifespan` before anything else.

---

## 3 · Correlation ID middleware (`app/middleware/correlation.py`)

Generates a `request_id` for every incoming request and stores it in a `contextvars.ContextVar` so it is available anywhere in the call stack without passing it explicitly.

```python
import uuid
from contextvars import ContextVar
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

# Module-level context variable — safe for async concurrency
_request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def get_request_id() -> str:
    return _request_id_var.get()


class CorrelationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Honour an upstream ID (e.g. from a gateway) or generate a new one
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = _request_id_var.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            _request_id_var.reset(token)
```

---

## 4 · Log filter that injects request_id into every record

```python
import logging
from app.middleware.correlation import get_request_id


class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True
```

Add to the formatter string: `"%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s"` and attach the filter to the root handler.

Updated `configure_logging`:

```python
def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        jsonlogger.JsonFormatter(
            fmt="%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    handler.addFilter(RequestIDFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level.upper())
```

---

## 5 · Register in `app/main.py`

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.logging import configure_logging
from app.middleware.correlation import CorrelationMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()       # must be first
    # ... other startup (DB, Redis) ...
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(CorrelationMiddleware)
```

---

## 6 · Usage in any module

```python
from app.core.logging import get_logger

logger = get_logger(__name__)   # call at module level

async def process_item(item_id: str) -> None:
    logger.info("processing started", extra={"item_id": item_id})
    try:
        result = await do_work(item_id)
        logger.info("processing complete", extra={"item_id": item_id, "result_size": len(result)})
    except Exception as exc:
        logger.error("processing failed", extra={"item_id": item_id, "error": str(exc)})
        raise
```

**Output** (one JSON object per line):

```json
{"asctime": "2026-01-01T12:00:00", "levelname": "INFO", "name": "app.services.processor", "request_id": "a1b2c3d4", "message": "processing started", "item_id": "xyz"}
```

---

## 7 · Config

```python
# app/core/config.py
class Settings(BaseSettings):
    log_level: str = "INFO"   # DEBUG | INFO | WARNING | ERROR
```

---

## Rules

- No `print()` in application code.
- Structured fields only via `extra={}`.
- Inside `except`: use `logger.exception()`, not `logger.error`.
- Log from services; keep routes thin.

---

## Gotchas

- `configure_logging()` must be called **before** any `logging.getLogger()` call elsewhere in startup — once the root logger has a handler attached, subsequent `getLogger` calls inherit it. If you call it after `open_db()`, DB connection logs miss the JSON format.
- Attach `RequestIDFilter` to the **handler**, not the logger — filters on a logger don't propagate to child loggers, so only the root logger's handler sees every record.
- `ContextVar` is safe for async concurrency but the `token` from `.set()` must be `.reset(token)` in a `finally` block; if you skip the reset, the request_id leaks into the next request reusing that coroutine task.
- Uvicorn has its own loggers (`uvicorn`, `uvicorn.access`, `uvicorn.error`). Set `log_config=None` in the `uvicorn.run()` call (or in `CMD`) to prevent Uvicorn from overwriting your JSON formatter on startup.

## Checklist

- [ ] `python-json-logger` installed
- [ ] `configure_logging()` called first in `lifespan`
- [ ] `CorrelationMiddleware` registered on the app
- [ ] `RequestIDFilter` attached to the root log handler
- [ ] `X-Request-ID` header returned on every response
- [ ] All modules use `get_logger(__name__)`, never `print()`
- [ ] Structured fields passed via `extra={}`, not f-strings in the message
- [ ] `logger.exception()` used inside `except` blocks
