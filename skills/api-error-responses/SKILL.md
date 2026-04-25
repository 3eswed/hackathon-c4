---
name: api-error-responses
description: >-
  Implement RFC 9457 Problem Details standard for consistent JSON error
  responses in FastAPI. Use when setting up error handling, replacing bare
  HTTPException raises, or ensuring all API errors return a machine-readable
  shape with type, title, status, detail, and request_id. Keywords: error
  handling, error responses, RFC 9457, problem details, AppError, HTTPException.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Consistent API Error Responses (RFC 9457 — Problem Details)

Response body follows [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457).

## The shape

```json
{
  "type": "https://errors.example.com/validation-error",
  "title": "Validation Error",
  "status": 422,
  "detail": "The field 'email' must be a valid email address.",
  "instance": "/api/v1/users",
  "request_id": "a1b2-c3d4"
}
```

| Field | Required | Description |
|---|---|---|
| `type` | Yes | URI identifying the error class (can be a docs URL or `about:blank`) |
| `title` | Yes | Short, human-readable summary of the error type |
| `status` | Yes | HTTP status code |
| `detail` | No | Human-readable explanation specific to this occurrence |
| `instance` | No | URI of the specific request that caused the error |
| `request_id` | No | Correlation ID for log lookup (add this — RFC allows extensions) |

---

## Folder layout

```
app/
├── core/
│   └── errors.py        ← ProblemDetail model + exception handlers
└── main.py              ← register handlers
```

---

## 1 · ProblemDetail model (`app/core/errors.py`)

```python
from __future__ import annotations
from typing import Any
from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ProblemDetail(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    # Allow arbitrary extension fields (e.g. "errors" list for validation)
    model_config = {"extra": "allow"}

    def response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status,
            content=self.model_dump(exclude_none=True),
            media_type="application/problem+json",   # RFC 9457 content type
        )
```

---

## 2 · Custom exception class

```python
class AppError(Exception):
    """Raise this anywhere in the app to return a structured error response."""

    def __init__(
        self,
        status: int,
        title: str,
        detail: str | None = None,
        error_type: str = "about:blank",
        **extensions: Any,
    ) -> None:
        self.status = status
        self.title = title
        self.detail = detail
        self.error_type = error_type
        self.extensions = extensions
        super().__init__(detail or title)
```

---

## 3 · Exception handlers (`app/core/errors.py`, continued)

```python
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.middleware.correlation import get_request_id   # from structured-logging skill


def _problem(request: Request, status: int, title: str, detail: str | None = None, **kw) -> JSONResponse:
    return ProblemDetail(
        status=status,
        title=title,
        detail=detail,
        instance=str(request.url.path),
        request_id=get_request_id(),
        **kw,
    ).response()


def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return _problem(
            request,
            status=exc.status,
            title=exc.title,
            detail=exc.detail,
            type=exc.error_type,
            **exc.extensions,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(request, status=exc.status_code, title=str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _problem(
            request,
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Validation Error",
            detail="One or more fields failed validation.",
            errors=exc.errors(),   # extension field: list of individual errors
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # Log the full traceback here (never expose it to clients)
        import logging
        logging.getLogger(__name__).exception("Unhandled error")
        return _problem(
            request,
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            title="Internal Server Error",
            detail="An unexpected error occurred. Please try again later.",
        )
```

---

## 4 · Register in `app/main.py`

```python
from app.core.errors import register_exception_handlers

app = FastAPI(lifespan=lifespan)
register_exception_handlers(app)
```

---

## 5 · Raising errors in services and routes

```python
from app.core.errors import AppError

# In a service:
async def get_item(item_id: str) -> Item:
    item = await db.get(item_id)
    if item is None:
        raise AppError(
            status=404,
            title="Not Found",
            detail=f"Item '{item_id}' does not exist.",
            error_type="https://errors.example.com/not-found",
        )
    return item
```

Use `AppError`, not bare `HTTPException`.

---

## 6 · Frontend: single global error handler

```typescript
// src/api/client.ts
async function apiFetch<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    const problem = await res.json();
    // problem.type, problem.title, problem.detail, problem.request_id
    throw new ApiError(problem);
  }
  return res.json();
}

class ApiError extends Error {
  constructor(public readonly problem: ProblemDetail) {
    super(problem.detail ?? problem.title);
  }
}
```

---

## Standard status codes

| Situation | Status | Title |
|---|---|---|
| Resource not found | 404 | Not Found |
| Validation failure | 422 | Validation Error |
| Business rule violation | 409 | Conflict |
| Unauthenticated | 401 | Unauthorized |
| Forbidden | 403 | Forbidden |
| Rate limited | 429 | Too Many Requests |
| Unhandled exception | 500 | Internal Server Error |

---

## Gotchas

- FastAPI fires **two separate exception types** for built-in errors: `fastapi.exceptions.RequestValidationError` for request body/query validation, and `starlette.exceptions.HTTPException` for 404/405/method-not-allowed. You must register handlers for **both** — handling only one leaves the other returning FastAPI's default format.
- The bare `Exception` handler catches **everything including `_CachedResponse`** (from the idempotency-keys skill). Register the `_CachedResponse` handler **before** the bare `Exception` handler so it takes priority.
- `JSONResponse` uses `media_type="application/problem+json"`.
- `detail` is user-safe only; log stack traces and SQL errors server-side, never in the response body.

## Checklist

- [ ] `ProblemDetail` model defined with `media_type="application/problem+json"`
- [ ] `AppError` exception class defined
- [ ] Handler registered for `AppError`, `HTTPException`, `RequestValidationError`, and bare `Exception`
- [ ] Unhandled exception handler logs the traceback but never exposes it in the response
- [ ] `request_id` included in every error response
- [ ] Services raise `AppError`, never bare `HTTPException`
- [ ] Frontend has one global error handler that parses `ProblemDetail`
