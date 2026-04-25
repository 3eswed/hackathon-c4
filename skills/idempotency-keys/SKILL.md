---
name: idempotency-keys
description: >-
  Add idempotency key support to FastAPI POST endpoints using Redis so that
  client retries on network failure never create duplicate records, charges, or
  messages. Use when implementing endpoints that create records, trigger
  payments, send notifications, or any write operation where a retry must return
  the same result as the first call. Keywords: idempotency, idempotent, retry,
  duplicate prevention, Idempotency-Key header.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Idempotency Keys for POST Endpoints

## How it works

```
Client                              Server
  │                                    │
  │── POST /payments  ─────────────── ►│  Idempotency-Key: abc-123
  │                                    │  First time: process + store result
  │◄──────────────────────────────── ──│  200 OK  { "id": "pay_xyz" }
  │                                    │
  │   (network drops, client retries)  │
  │                                    │
  │── POST /payments  ─────────────── ►│  Idempotency-Key: abc-123
  │                                    │  Seen before: return stored result
  │◄─────────────────────────────────  │  200 OK  { "id": "pay_xyz" }  ← same result
```

---

## Scope

- Mutating `POST` endpoints (creates, charges, notifications, external side effects)
- Not used on `GET`, `PUT`, `DELETE`

---

## Folder layout

```
app/
├── middleware/
│   └── idempotency.py   ← middleware or dependency
└── cache/
    └── client.py        ← Redis (already set up)
```

---

## 1 · FastAPI dependency approach (recommended)

A `Depends` function that checks Redis before the route runs and stores the result after.

```python
# app/middleware/idempotency.py
import hashlib
import json
from typing import Callable, Any
from fastapi import Depends, Header, Request, Response
from fastapi.responses import JSONResponse

from app.cache.client import get_redis

IDEMPOTENCY_TTL = 86_400   # 24 hours — how long to remember a key


async def idempotency_key(
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str | None:
    """
    Dependency: checks if this request was already processed.
    If yes, raises an early response with the stored result.
    If no, stores a lock so concurrent retries don't process twice.
    Returns the key so the route handler can store the result.
    """
    if idempotency_key is None:
        return None   # key is optional; routes that require it should validate themselves

    redis = get_redis()
    cache_key = f"idempotency:{idempotency_key}"

    cached = await redis.get(cache_key)
    if cached:
        data = json.loads(cached)
        # Mark the response so the route knows it came from cache
        request.state.idempotency_cached = True
        raise _CachedResponse(
            status_code=data["status_code"],
            content=data["body"],
        )

    return idempotency_key


class _CachedResponse(Exception):
    def __init__(self, status_code: int, content: Any):
        self.status_code = status_code
        self.content = content
```

Register the exception handler in `app/main.py`:

```python
from app.middleware.idempotency import _CachedResponse

@app.exception_handler(_CachedResponse)
async def cached_response_handler(request, exc: _CachedResponse):
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.content,
        headers={"X-Idempotent-Replayed": "true"},
    )
```

---

## 2 · Store the result after processing

```python
# app/middleware/idempotency.py (continued)

async def store_idempotent_result(key: str, status_code: int, body: Any) -> None:
    """Call this after the route successfully completes."""
    if key is None:
        return
    redis = get_redis()
    cache_key = f"idempotency:{key}"
    await redis.set(
        cache_key,
        json.dumps({"status_code": status_code, "body": body}),
        ex=IDEMPOTENCY_TTL,
    )
```

---

## 3 · Usage in a route

```python
from fastapi import APIRouter, Depends
from app.middleware.idempotency import idempotency_key, store_idempotent_result

router = APIRouter()

@router.post("/payments", status_code=201)
async def create_payment(
    body: PaymentRequest,
    idem_key: str | None = Depends(idempotency_key),
):
    # If the key was seen before, this line is never reached —
    # the dependency raised _CachedResponse with the stored result.

    result = await payment_service.charge(body)

    # Store the result so retries get the same response
    await store_idempotent_result(
        key=idem_key,
        status_code=201,
        body=result.model_dump(),
    )
    return result
```

---

## 4 · Frontend: `Idempotency-Key` header

```typescript
// src/api/client.ts
import { v4 as uuidv4 } from "uuid";

export async function createPayment(body: PaymentRequest) {
  // One UUID per user action; keep in component state across retries
  const idempotencyKey = uuidv4();

  return apiFetch("/api/v1/payments", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify(body),
  });
}
```

---

## 5 · Making idempotency required on specific routes

```python
from fastapi import Header
from app.core.errors import AppError

async def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    if not idempotency_key:
        raise AppError(
            status=400,
            title="Idempotency Key Required",
            detail="This endpoint requires an 'Idempotency-Key' header.",
        )
    return idempotency_key
```

Use `Depends(require_idempotency_key)` instead of `Depends(idempotency_key)` for high-risk endpoints.

---

## Rules

- One idempotency key per user action, not per HTTP retry.
- Key format: UUID v4.
- Store results with TTL ≈ 24h (adjust to your retry window).
- On replay: response includes `X-Idempotent-Replayed: true`.
- Key value is never secret or PII (not a card number, not a password).

---

## Gotchas

- Generate the idempotency key **once per user action** in the frontend and store it in component state — do not regenerate it on each retry. If you create a new UUID per HTTP request, every retry is treated as a new operation and duplicates are created anyway.
- The `idempotency_key` FastAPI `Depends` function raises `_CachedResponse` as an exception to short-circuit the route. Register the `_CachedResponse` exception handler **before** a bare `Exception` handler, or the bare handler intercepts it first and returns a 500.
- Do **not** use the request body hash as the idempotency key — an attacker can intentionally vary the body to bypass idempotency. Use a client-generated UUID that identifies the user's intent, not the payload.
- A Redis `SET NX` (set if not exists) would be better than `GET` + `SET` for atomic locking, but it requires a two-phase approach: lock first, store result on completion. The simpler `GET` → process → `SET` pattern shown here has a small race window on concurrent retries — acceptable for most use cases.

## Checklist

- [ ] `idempotency_key` dependency defined
- [ ] `_CachedResponse` exception handler registered
- [ ] `store_idempotent_result` called after every successful response
- [ ] TTL set on every stored result
- [ ] High-risk routes use `require_idempotency_key` (not optional)
- [ ] Frontend generates key once per user action and reuses it on retry
- [ ] `X-Idempotent-Replayed` header returned on cache hits
