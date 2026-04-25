---
name: fastapi-sse-streaming
description: >-
  Stream real-time progress events from FastAPI to a browser client using
  Server-Sent Events over a POST endpoint with an asyncio Queue-based
  producer/consumer pattern. Use when a long-running task (file processing,
  batch AI pipeline, multi-step workflow) needs to push incremental status
  updates to the frontend without WebSockets. Keywords: SSE, Server-Sent
  Events, streaming, real-time, progress updates, StreamingResponse, asyncio
  Queue.
metadata:
  author: mo
  version: "1.0"
---

# Skill: FastAPI SSE Streaming (Server-Sent Events over POST)

## Folder layout

```
app/
├── models/
│   └── stream_events.py    ← typed Pydantic event models
├── services/
│   └── <task>_processor.py ← async generator / queue-based worker
└── api/v1/routes/
    └── <task>.py           ← StreamingResponse endpoint
```

---

## 1 · Typed events (`app/models/stream_events.py`)

Use a Pydantic discriminated union on `type`; mirror the same union in TypeScript.

```python
from typing import Annotated, Literal, Union
from pydantic import BaseModel, Field

class PingEvent(BaseModel):
    type: Literal["ping"] = "ping"

class StatusEvent(BaseModel):
    type: Literal["status"] = "status"
    item_id: str           # identify which item this status belongs to
    stage: str             # e.g. "validating", "processing", "saving"
    status: str            # e.g. "in_progress", "done", "error"

class ResultEvent(BaseModel):
    type: Literal["result"] = "result"
    item_id: str
    data: dict             # shape is task-specific

class SummaryEvent(BaseModel):       # sentinel — signals stream end
    type: Literal["summary"] = "summary"
    total: int
    failed: int

# Discriminated union used in OpenAPI schema
StreamEvent = Annotated[
    Union[PingEvent, StatusEvent, ResultEvent, SummaryEvent],
    Field(discriminator="type"),
]
```

Include a sentinel event (e.g. `summary`) as the stream terminator.

---

## 2 · Producer (queue-based worker)

```python
import asyncio
from app.models.stream_events import StatusEvent, ResultEvent, SummaryEvent

class BatchProcessor:
    """Replace with your own class name and processing logic."""

    async def run_stream(
        self,
        items: list[bytes],        # or whatever input type makes sense
        ids: list[str],
        queue: asyncio.Queue,
    ) -> None:
        failed = 0
        for item_id, payload in zip(ids, items):
            try:
                await queue.put(StatusEvent(item_id=item_id, stage="step_one", status="in_progress"))
                intermediate = await step_one(payload)
                await queue.put(StatusEvent(item_id=item_id, stage="step_one", status="done"))

                await queue.put(StatusEvent(item_id=item_id, stage="step_two", status="in_progress"))
                result = await step_two(intermediate)
                await queue.put(ResultEvent(item_id=item_id, data=result))
            except Exception:
                await queue.put(StatusEvent(item_id=item_id, stage="step_one", status="error"))
                failed += 1

        await queue.put(SummaryEvent(total=len(items), failed=failed))
```

The processor only knows about the `Queue` — it never touches HTTP.

---

## 3 · SSE endpoint (`app/api/v1/routes/<task>.py`)

```python
import asyncio
from fastapi import APIRouter, UploadFile
from fastapi.responses import StreamingResponse
from app.models.stream_events import SummaryEvent
from app.services.<task>_processor import BatchProcessor

router = APIRouter()
_processor = BatchProcessor()   # module-level singleton; loaded once at startup

@router.post("/stream")
async def stream_items(files: list[UploadFile]):
    raw = [(await f.read(), f.filename) for f in files]
    queue: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(
        _processor.run_stream(
            [r[0] for r in raw],
            [r[1] for r in raw],
            queue,
        )
    )

    async def event_generator():
        # 1. Ping immediately so the client knows the stream is open
        yield 'data: {"type":"ping"}\n\n'

        try:
            while True:
                event = await queue.get()
                yield f"data: {event.model_dump_json()}\n\n"
                if isinstance(event, SummaryEvent):
                    break
        except asyncio.CancelledError:
            task.cancel()
        finally:
            if not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(asyncio.shield(task), timeout=1.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",    # disable nginx buffering
            "Connection": "keep-alive",
        },
    )
```

---

## 4 · Frontend: async generator SSE reader

```typescript
// api/<task>.ts
export async function* streamProcess(
  payload: FormData | Record<string, unknown>,  // adapt to your request shape
): AsyncGenerator<StreamEvent> {
  const body =
    payload instanceof FormData ? payload : JSON.stringify(payload);
  const headers =
    payload instanceof FormData ? undefined : { "Content-Type": "application/json" };

  const res = await fetch("/api/v1/<task>/stream", { method: "POST", body, headers });
  if (!res.ok || !res.body) throw new Error("Stream failed");

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8", { stream: true });
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });

    const lines = buf.split("\n");
    buf = lines.pop() ?? "";           // keep incomplete last line

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const raw = line.slice(6).trim();
      if (!raw) continue;
      const event: StreamEvent = JSON.parse(raw);
      if (event.type === "ping") continue;
      yield event;
      if (event.type === "summary") return;
    }
  }
}
```

Use in a React hook:

```typescript
// hooks/useStream.ts
import { useState } from "react";
import { streamProcess } from "@/api/<task>";

export function useStream() {
  const [progress, setProgress] = useState<Map<string, string>>(new Map());

  async function start(input: FormData) {
    for await (const event of streamProcess(input)) {
      if (event.type === "status") {
        setProgress(prev => new Map(prev).set(event.item_id, event.stage));
      }
    }
  }

  return { progress, start };
}
```

---

## 5 · Type alignment rule

Mirror the Pydantic event models exactly in TypeScript to avoid silent mismatches.

| Python | TypeScript |
|---|---|
| `Literal["status"]` | `type: "status"` |
| `Union[...] discriminated by "type"` | `type StreamEvent = PingEvent \| StatusEvent \| ResultEvent \| SummaryEvent` |

---

## Gotchas

- Without `X-Accel-Buffering: no`, nginx buffers the **entire** SSE response and the client sees nothing until the stream ends — the whole point of streaming is lost. Always include this header.
- The first `yield 'data: {"type":"ping"}\n\n'` is essential — without it, the browser `fetch()` doesn't resolve until the first chunk arrives, so the client appears to hang while work starts.
- `asyncio.Queue` is not thread-safe — only use it within a single event loop. Do not share the queue between `asyncio.create_task()` and a `threading.Thread`.
- The sentinel event (`SummaryEvent`) must be `yield`ed to the client **before** the generator returns — if the generator closes before the client reads the sentinel, the client loop exits on `done: true` from the reader, which is indistinguishable from a network drop.

## Checklist

- [ ] First yield is a `ping` event so the client opens before work starts
- [ ] One sentinel event type (e.g. `summary`) signals end-of-stream
- [ ] Producer only receives a `Queue` — decoupled from HTTP
- [ ] `CancelledError` handling cancels the background task
- [ ] `X-Accel-Buffering: no` header prevents nginx from batching chunks
- [ ] Frontend splits on `\n` and buffers incomplete lines
- [ ] Frontend skips `type === "ping"` lines
- [ ] TS event types mirror Python Pydantic models
- [ ] Module-level processor singleton (heavy initialisation done once at import time)
