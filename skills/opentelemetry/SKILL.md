---
name: opentelemetry
description: >-
  Wire OpenTelemetry auto-instrumentation for FastAPI, SQLAlchemy, and Redis to
  emit distributed traces. Use when adding observability to identify slow
  queries or service bottlenecks, connecting to Jaeger, Grafana Tempo, or
  Datadog, or when logs alone are not enough to diagnose latency. Keywords:
  OpenTelemetry, OTel, tracing, distributed traces, observability, Jaeger,
  spans, metrics, instrumentation.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Observability with OpenTelemetry (FastAPI)

## Folder layout

```
app/
└── core/
    └── telemetry.py    ← OTel setup (call once at startup)
```

---

## 1 · Install

```toml
# pyproject.toml
"opentelemetry-sdk>=1.24",
"opentelemetry-instrumentation-fastapi>=0.45b0",
"opentelemetry-instrumentation-sqlalchemy>=0.45b0",
"opentelemetry-instrumentation-redis>=0.45b0",
"opentelemetry-instrumentation-httpx>=0.45b0",
"opentelemetry-exporter-otlp>=1.24",          # export to any OTel collector
```

---

## 2 · Setup (`app/core/telemetry.py`)

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

from app.core.config import settings


def configure_telemetry(app) -> None:
    """
    Wire up OpenTelemetry tracing.
    Call once during lifespan startup, before any other initialisation.
    """
    if not settings.otlp_endpoint:
        return   # skip if no collector is configured (local dev without Jaeger)

    resource = Resource.create({
        "service.name": settings.service_name,
        "service.version": settings.service_version,
        "deployment.environment": settings.app_env,
    })

    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=settings.otlp_endpoint)
        )
    )
    trace.set_tracer_provider(provider)

    # Auto-instrument everything — no code changes needed in routes or services
    FastAPIInstrumentor.instrument_app(app)
    SQLAlchemyInstrumentor().instrument(engine=engine)  # pass your async engine
    RedisInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()
```

---

## 3 · Config (`app/core/config.py`)

```python
class Settings(BaseSettings):
    service_name: str = "my-app"
    service_version: str = "1.0.0"
    app_env: str = "development"
    otlp_endpoint: str | None = None   # e.g. "http://jaeger:4317"
```

---

## 4 · Register in `app/main.py`

```python
from app.core.telemetry import configure_telemetry
from app.db.engine import engine   # pass to SQLAlchemyInstrumentor

@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    configure_telemetry(app)   # second — after logging, before everything else
    await open_db()
    await open_redis()
    yield
    await close_redis()
    await close_db()
```

---

## 5 · Manual spans for important operations

Auto-instrumentation covers DB and HTTP. Add manual spans for custom business logic that you want to see in traces.

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

async def process_document(doc_id: str, content: bytes) -> dict:
    with tracer.start_as_current_span("process_document") as span:
        span.set_attribute("doc.id", doc_id)
        span.set_attribute("doc.size_bytes", len(content))

        with tracer.start_as_current_span("classify"):
            category = await classify(content)
            span.set_attribute("doc.category", category)

        with tracer.start_as_current_span("extract"):
            result = await extract(content, category)

        return result
```

In a trace viewer this shows as a waterfall:
```
process_document  ──────────────────────── 850ms
  classify        ─────── 420ms
  extract                ──────────── 380ms
```

---

## 6 · Add trace ID to log lines (correlate logs ↔ traces)

```python
# app/core/logging.py — extend RequestIDFilter
from opentelemetry import trace as otel_trace

class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        # Inject the current OTel trace ID so log lines link to spans
        span = otel_trace.get_current_span()
        ctx = span.get_span_context()
        record.trace_id = format(ctx.trace_id, "032x") if ctx.is_valid else "-"
        return True
```

Update the formatter to include `%(trace_id)s`. Now every log line links to its trace.

---

## 7 · Local development with Jaeger

Add Jaeger to `docker-compose.yml` for local trace visualisation — no account or cloud needed.

```yaml
jaeger:
  image: jaegertracing/all-in-one:latest
  ports:
    - "16686:16686"    # Jaeger UI  →  http://localhost:16686
    - "4317:4317"      # OTLP gRPC  ←  app sends spans here
  environment:
    COLLECTOR_OTLP_ENABLED: "true"
```

```env
# backend/.env
OTLP_ENDPOINT=http://jaeger:4317
SERVICE_NAME=my-app
```

Open `http://localhost:16686` to see traces.

---

## 8 · What auto-instrumentation captures automatically

| Library | What is traced |
|---|---|
| FastAPI | Every HTTP request: method, path, status, latency |
| SQLAlchemy | Every query: SQL text, duration, table |
| Redis | Every command: GET/SET/DEL, key, duration |
| HTTPX | Every outbound HTTP call: URL, method, status |

---

## Rules

- `configure_telemetry()` must be called before any instrumented library is used (early in `lifespan`).
- `OTLP_ENDPOINT` should be `None` in local dev if you don't want Jaeger — OTel silently no-ops.
- Add manual spans for any operation taking >100ms that isn't auto-instrumented.
- Always set `service.name` and `deployment.environment` on the resource — without them, traces from different services and environments mix together.

---

## Gotchas

- `SQLAlchemyInstrumentor().instrument(engine=engine)` must be called **after** the engine is created and **after** `trace.set_tracer_provider(provider)` — calling it before the provider is set means spans are emitted to a no-op tracer and silently discarded.
- `FastAPIInstrumentor.instrument_app(app)` must be called **after** all routes are registered — routes added after instrumentation are not traced.
- Without `OTLP_ENDPOINT` configured, the `OTLPSpanExporter` will try to connect to `localhost:4317` and log a warning on every request. Guard the setup with `if not settings.otlp_endpoint: return` to silently no-op in local dev.
- OTel auto-instrumentation patches libraries at import time — if `SQLAlchemyInstrumentor().instrument()` is called before `from sqlalchemy import ...`, it has nothing to patch. Always call instrument functions after imports.

## Checklist

- [ ] OTel SDK + instrumentation packages installed
- [ ] `configure_telemetry()` called early in `lifespan`
- [ ] `service.name`, `service.version`, `deployment.environment` set on the resource
- [ ] `SQLAlchemyInstrumentor` passed the actual engine instance
- [ ] `OTLP_ENDPOINT` in config (optional, no-op when unset)
- [ ] Jaeger in `docker-compose.yml` for local dev
- [ ] Manual spans added for business-critical operations >100ms
- [ ] `trace_id` injected into log records for log ↔ trace correlation
