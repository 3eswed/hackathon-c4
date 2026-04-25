---
name: python-backend
description: >-
  Core architecture, coding conventions, and SOLID principles for Python FastAPI
  backend services. Use when starting a new Python backend service, reviewing
  code quality standards, setting up project structure, or applying consistent
  patterns for configuration, logging, class organisation, and type hints.
  Keywords: FastAPI, Python backend, SOLID, coding conventions, Pydantic
  settings, SecretStr, uv, lifespan.
metadata:
  author: mo
  version: "1.0"
---

# Python Backend Development Skills & Standards

## 🛠 Tech Stack & Tooling

*   **Language:** Python 3.10+
*   **Package Management:** `uv` (Extremely fast Python package installer and resolver)
*   **Web Framework:** FastAPI
*   **Data Validation:** Pydantic
*   **Configuration:** YAML (for logic/settings) & `.env` (for secrets via `python-dotenv`)
*   **Database & Auth:** Supabase
*   **Payments:** Stripe
*   **Email:** Resend
*   **AI/Agentic Workflows:** LangChain & LangGraph
*   **LLM Observability:** Langfuse
*   **Design Paradigm:** SOLID Principles

---

## 🏗 Core Architecture: SOLID Principles

All code must be structured around the SOLID principles:
1.  **Single Responsibility Principle (SRP):** A class or module should have one, and only one, reason to change.
2.  **Open/Closed Principle (OCP):** Software entities should be open for extension, but closed for modification.
3.  **Liskov Substitution Principle (LSP):** Subtypes must be substitutable for their base types.
4.  **Interface Segregation Principle (ISP):** Clients should not be forced to depend on methods they do not use.
5.  **Dependency Inversion Principle (DIP):** Depend on abstractions (interfaces/ABCs), not concretions.

---

## 📜 Strict Coding Guidelines

### 1. Class Organization
To maintain readability, methods within a class must follow this exact sequence:
1.  `__init__`: The constructor always comes first.
2.  **Public Static/Class Methods:** `@staticmethod` or `@classmethod` that provide utility.
3.  **Public Methods:** The primary interface for the class.
4.  **Private Methods:** Prefixed with `_`, containing internal logic.
5.  **Magic Methods:** Other dunder methods (e.g., `__str__`, `__call__`, `__repr__`) at the bottom.

### 2. Abstract Base Classes (ABC)
When creating a blueprint for other classes, use the `Base` prefix to explicitly signal that the class is not intended to be instantiated directly.
*   **Pattern:** `class Base<ClassName>(ABC):`
*   **Example:** `class BaseAgent(ABC):`

### 3. Type Hinting
Use the modern pipe operator (`|`) for Union types to improve clarity.
*   **Style:** `variable_name: type | None = None`
*   **Example:** `configuration: dict | None = None`

### 4. Module Exports (`__init__.py`)
To maintain a clean public API and support "star" imports safely, define exports at the very top of the file **before** any logic or imports.
```python
__all__ = ["BaseAgent", "ResearchAgent"]

from .base import BaseAgent
from .research import ResearchAgent
```

### 5. Docstrings
To keep the codebase concise and reduce vertical bloat, docstrings **must be limited to a single line**. Avoid multi-line descriptions; use internal comments if complex logic requires explanation.
*   **Rule:** Use triple quotes on a single line.
```python
def fetch_user_data(user_id: str) -> dict | None:
    """Retrieve user metadata from the database."""
    ...
```

### 6. Enums
Always use `Enum` for discrete choices, states, configurations, or categorical variables to prevent magic strings and ensure type safety.

### 7. Logging
Always implement a logger. Never use `print()` statements for production logic, tracing, or debugging. 

### 8. Application Configuration
Everything must be entirely configurable without changing core code.
*   **Secrets via Pydantic:** Use `pydantic-settings` (`BaseSettings`) to validate and load all `.env` variables.
*   **Secret Types:** Any sensitive key (e.g., `Stripe API Key`, `Resend API Key`, `Supabase Service Role Key`) MUST be typed as `SecretStr` in your Pydantic model to prevent accidental exposure in logs.
*   **App Logic/Settings:** Application-specific behavior, string templates, or feature flags should be managed via `.yaml` configuration files.

---

## 9. Application Lifespan (Startup & Teardown)

Use FastAPI's `lifespan` context manager for **all** startup and teardown logic.  
`@app.on_event("startup")` / `@app.on_event("shutdown")` are deprecated — never use them.

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ──────────────────────────────────────────────
    # Initialise resources in dependency order:
    #   infrastructure (DB, Redis, HTTP clients) first,
    #   then application services that depend on them.
    await open_db()         # async DB engine / connection pool
    await open_redis()      # Redis client
    await load_models()     # ML models, prompt configs, etc.

    yield  # ← application runs here

    # ── Teardown ─────────────────────────────────────────────
    # Reverse order: application services first, infrastructure last.
    await close_redis()
    await close_db()

app = FastAPI(lifespan=lifespan)
```

**Rules:**
- Everything that is expensive to initialise (DB pool, Redis, loaded models) goes in `lifespan`, never on the first request.
- Teardown must mirror startup in **reverse order** to avoid use-after-free.
- Keep each resource's `open_*` / `close_*` functions in its own module (`db/engine.py`, `cache/client.py`, etc.) — `lifespan` only orchestrates them.
- If a resource fails to open (e.g. DB unreachable), let the exception propagate — the app should not start in a broken state.

---

## 💻 Comprehensive Example
See [examples/agent.py](file:///d:/mo_skills/python_backend/examples/agent.py) for a standard implementation.
