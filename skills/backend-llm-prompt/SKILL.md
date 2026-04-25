---
name: backend-llm-prompt
description: >-
  Defines the exact pattern for adding LLM-powered features to the FastAPI
  backend. Use when adding a new AI endpoint, writing a prompt YAML, creating
  a service that calls an LLM, or wiring a new route into the API. Covers
  folder structure, YAML config schema, LLMService usage, caching, and the
  full end-to-end checklist.
---

# Backend LLM Prompt System

## Folder layout

```
backend/
├── app/
│   ├── resources/
│   │   └── prompts/          ← one YAML per task
│   ├── services/
│   │   ├── llm_service.py    ← single LiteLLM wrapper (never call litellm directly)
│   │   └── <task>_service.py ← one service per AI task
│   └── api/v1/routes/
│       └── <task>.py         ← one route file per AI endpoint
```

## Prompt YAML schema

Every file under `app/resources/prompts/` must have **all** of these keys:

```yaml
# ── Identity ──────────────────────────────────────────────────────────────────
prompt_name: snake_case_unique_name   # used as JSON schema name for structured calls

# ── LLM settings ─────────────────────────────────────────────────────────────
model: openai/gpt-4o        # LiteLLM model string — always prefix with provider/
temperature: 0.3            # 0.0 = deterministic, 1.0 = required by o-series
top_p: 1.0                  # omit for o-series (drop_params=True handles it)
max_tokens: 512             # keep small for plain-text; up to 8192 for JSON extraction
reasoning_effort: null      # null for gpt-* models; "low"|"medium"|"high" for o-series

# ── Prompts ───────────────────────────────────────────────────────────────────
system_prompt: |
  <Role + output rules. End with explicit format instructions.>

user_prompt_template: |
  <Context label>:
  ───────────────────────────────────────────────────────────────
  {text}
  ───────────────────────────────────────────────────────────────
  <Output label>:
```

### Model selection guide

| Use case | Model | Temperature |
|---|---|---|
| Classification / deterministic label | `openai/gpt-4o-mini` | `0.0` |
| JSON extraction (structured data) | `openai/gpt-4o` | `0.0` |
| Free-text narrative / summary | `openai/gpt-4o` | `0.3` |
| Reasoning / differential diagnosis | `openai/gpt-4o` | `0.2` |
| Deep reasoning (when latency acceptable) | `openai/o4-mini` | `1.0` + `reasoning_effort: medium` |

**Note**: `litellm.drop_params = True` is set globally — unsupported params (e.g. `top_p` on o-series) are silently dropped.

---

## LLMService — the only LiteLLM entry point

```python
from app.services.llm_service import LLMService, PromptConfig

_llm    = LLMService()                               # call once at module level
_config = LLMService.load_prompt_config("my.yaml")   # loads from resources/prompts/
```

### Call pattern A — free text (returns `str`)

```python
result: str = await _llm.call(config=_config, text=patient_data)
text = str(result).strip()
```

### Call pattern B — structured JSON (returns Pydantic model)

```python
from app.models.my_model import MyExtraction

result = await _llm.call(
    config=_config,
    text=raw_text,
    response_model=MyExtraction,   # LLMService enforces strict JSON schema
)
# result is a validated MyExtraction instance
```

The Pydantic model's JSON schema is automatically converted to OpenAI strict mode (all properties required, `additionalProperties: false`).

---

## Service pattern

```python
# app/services/my_service.py
import json, logging
from typing import Any
from app.cache.client import get_cached_X, set_cached_X
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)
_llm    = LLMService()
_config = LLMService.load_prompt_config("my_task.yaml")

async def run_my_task(
    documents: list[dict[str, Any]],
    *,
    patient_id: str | None = None,
) -> str:
    # 1. Try Redis cache (always wrap in try/except — Redis may be unavailable)
    if patient_id:
        try:
            cached = await get_cached_X(patient_id)
            if cached:
                return cached
        except Exception as exc:
            logger.warning("Redis cache read failed: %s", exc)

    # 2. Build input
    payload = [{"category": d.get("category"), "data": d.get("extracted_data")}
               for d in documents]
    text = json.dumps(payload, indent=2, default=str)

    # 3. Call LLM
    result = await _llm.call(config=_config, text=text)
    output = str(result).strip()

    # 4. Persist to cache
    if patient_id:
        try:
            await set_cached_X(patient_id, output)
        except Exception as exc:
            logger.warning("Redis cache write failed: %s", exc)

    return output
```

---

## Route pattern

```python
# app/api/v1/routes/my_task.py
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Any
from app.services.my_service import run_my_task

router = APIRouter(prefix="/my-task", tags=["My Task"])

class MyRequest(BaseModel):
    documents: list[dict[str, Any]]
    patient_id: str | None = None

class MyResponse(BaseModel):
    result: str

@router.post("", response_model=MyResponse)
async def my_endpoint(req: MyRequest) -> MyResponse:
    if not req.documents:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="At least one document is required.")
    try:
        text = await run_my_task(req.documents, patient_id=req.patient_id)
        return MyResponse(result=text)
    except Exception as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=str(exc)) from exc
```

**Register in `app/api/v1/__init__.py`:**

```python
from .routes.my_task import router as my_task_router
v1_router.include_router(my_task_router)
```

---

## Redis cache helpers

Add per-feature helpers in `app/cache/client.py` following this pattern:

```python
MY_PREFIX = "my_feature"

def _my_key(patient_id: str) -> str:
    return f"{MY_PREFIX}:{patient_id}"

async def get_cached_X(patient_id: str) -> str | None:
    r = await get_redis()
    return await r.get(_my_key(patient_id))

async def set_cached_X(patient_id: str, value: str) -> None:
    r = await get_redis()
    await r.set(_my_key(patient_id), value, ex=SUMMARY_TTL)
```

`SUMMARY_TTL` defaults to 24 h (configured via `settings.summary_cache_ttl`).

---

## End-to-end checklist for a new AI feature

- [ ] `app/resources/prompts/<task>.yaml` — YAML with all required keys
- [ ] `app/services/<task>_service.py` — service with Redis try/except guard
- [ ] `app/api/v1/routes/<task>.py` — route with 422 guard and 500 handler
- [ ] `app/api/v1/__init__.py` — `include_router` added
- [ ] `app/cache/client.py` — `get_cached_X` / `set_cached_X` / `invalidate_X`
- [ ] Backend container restarted (`docker compose restart backend`)

---

## Common mistakes

| Mistake | Fix |
|---|---|
| Calling `litellm.acompletion` directly | Always use `LLMService.call()` |
| `o4-mini` with `top_p` → `UnsupportedParamsError` | Remove `top_p` from YAML; `drop_params=True` covers it |
| `o4-mini` with `temperature != 1.0` | o-series requires `temperature: 1.0` |
| Redis throws `RuntimeError` before LLM runs | Wrap both cache read and write in `try/except` |
| New route not reachable | Check `include_router` was added to `v1/__init__.py` |
| Pydantic model fails strict JSON | All fields must be present; use `field: X | None = None` for optionals |
