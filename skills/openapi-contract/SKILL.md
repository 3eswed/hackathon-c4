---
name: openapi-contract
description: >-
  Snapshot the FastAPI OpenAPI spec to a committed JSON file and generate
  TypeScript types from it for the frontend using openapi-typescript. Use when
  setting up frontend-backend type safety, preventing API contract drift, or
  ensuring the frontend TypeScript types always reflect the current backend
  Pydantic models. Keywords: OpenAPI, contract, TypeScript types, openapi-
  typescript, type safety, api.d.ts, schema generation.
metadata:
  author: mo
  version: "1.0"
---

# Skill: OpenAPI Contract Between Frontend and Backend

## Folder layout

```
<project>/
├── backend/
│   └── app/
│       └── main.py          ← FastAPI generates /openapi.json automatically
├── frontend/
│   ├── src/
│   │   └── types/
│   │       └── api.d.ts     ← GENERATED — never edit by hand
│   └── package.json
├── openapi.json             ← committed snapshot of the spec
└── Makefile / scripts/
    └── gen-types.sh         ← pulls spec → regenerates api.d.ts
```

---

## 1 · Backend: expose the spec

FastAPI generates `/openapi.json` and `/docs` automatically from your route definitions and Pydantic models.  
No extra setup is required — just make sure every request and response model is a Pydantic class (not `dict`).

```python
# app/main.py
from fastapi import FastAPI

app = FastAPI(
    title="My App",
    version="1.0.0",
    # Optionally pin the OpenAPI version:
    openapi_url="/openapi.json",
)
```

**Rules for a clean spec:**
- Every route must declare a response model: `@router.get("/items", response_model=list[ItemResponse])`.
- Use `status_code=` explicitly: `@router.post("/items", status_code=201, response_model=ItemResponse)`.
- Annotate error responses with `responses={404: {"model": ErrorResponse}}`.
- Name your Pydantic models clearly — they become TypeScript interface names.

---

## 2 · Snapshot the spec

Export the live spec to a file that gets committed to the repo.  
This makes spec changes visible in diffs and reviewable in PRs.

```bash
# scripts/export-spec.sh
#!/usr/bin/env bash
set -e
# Run the backend (or use the running dev server) and dump the spec
curl -s http://localhost:8000/openapi.json | python3 -m json.tool > openapi.json
echo "✓ openapi.json updated"
```

Or export directly from Python without starting the server:

```python
# scripts/export_spec.py
import json
from app.main import app

with open("openapi.json", "w") as f:
    json.dump(app.openapi(), f, indent=2)
```

Run this as part of the dev workflow after changing any route or Pydantic model.

---

## 3 · Frontend: generate TypeScript types

Use [`openapi-typescript`](https://openapi-ts.dev/) to generate a typed `api.d.ts` from the spec.

### Install

```bash
npm install --save-dev openapi-typescript
```

### Generate

```bash
# package.json scripts
"gen:types": "openapi-typescript ../openapi.json -o src/types/api.d.ts"
```

Or pointing at the live dev server:

```bash
"gen:types": "openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts"
```

Run after any backend change:

```bash
npm run gen:types
```

Commit `openapi.json` and `src/types/api.d.ts` in the same change set.

---

## 4 · Use the generated types in the API client

```typescript
// src/types/api.d.ts  (generated — do not edit)
export interface components {
  schemas: {
    ItemResponse: { id: string; title: string; metadata: Record<string, unknown> };
    CreateItemRequest: { title: string; metadata?: Record<string, unknown> };
    ErrorResponse: { detail: string };
  };
}

// src/api/items.ts  (hand-written client using generated types)
import type { components } from "@/types/api";

type ItemResponse = components["schemas"]["ItemResponse"];
type CreateItemRequest = components["schemas"]["CreateItemRequest"];

export async function fetchItems(): Promise<ItemResponse[]> {
  const res = await fetch("/api/v1/items");
  if (!res.ok) throw new Error("Failed to fetch items");
  return res.json();
}

export async function createItem(body: CreateItemRequest): Promise<ItemResponse> {
  const res = await fetch("/api/v1/items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("Failed to create item");
  return res.json();
}
```

**Never import types by writing them manually** — always derive from `components["schemas"]["…"]`.

---

## 5 · Advanced: fully typed fetch with `openapi-fetch`

For a stricter setup, use [`openapi-fetch`](https://openapi-ts.dev/openapi-fetch/) which infers request/response types directly from the spec at the call site.

```bash
npm install openapi-fetch
```

```typescript
// src/api/client.ts
import createClient from "openapi-fetch";
import type { paths } from "@/types/api";

export const apiClient = createClient<paths>({ baseUrl: "/" });

// Usage — request and response types are inferred automatically:
const { data, error } = await apiClient.GET("/api/v1/items/{id}", {
  params: { path: { id: "abc" } },
});
// data is typed as ItemResponse | undefined
```

---

## 6 · CI: detect contract drift

Add a CI step that re-exports the spec and fails if the committed `openapi.json` is stale.

```yaml
# .github/workflows/contract-check.yml
- name: Check OpenAPI spec is up to date
  run: |
    python scripts/export_spec.py
    git diff --exit-code openapi.json || \
      (echo "openapi.json is out of date — run 'python scripts/export_spec.py' and commit" && exit 1)
```

And a second step that verifies the generated types are committed:

```yaml
- name: Check generated types are up to date
  run: |
    npm run gen:types
    git diff --exit-code frontend/src/types/api.d.ts || \
      (echo "api.d.ts is out of date — run 'npm run gen:types' and commit" && exit 1)
```

---

## 7 · Workflow summary

```
Change Pydantic model or route
        ↓
python scripts/export_spec.py    → openapi.json
        ↓
npm run gen:types                → src/types/api.d.ts
        ↓
Commit openapi.json + api.d.ts in the same PR
```

---

## Gotchas

- `openapi-typescript` v7+ changed the output format — `components["schemas"]["X"]` works only with v7+. Earlier versions generate a flat `definitions` key instead. Pin to `openapi-typescript@^7` and note this in `package.json`.
- FastAPI generates OpenAPI 3.1 by default in recent versions; older versions generate 3.0. The two schemas have different `nullable` representations. If `api.d.ts` shows unexpected `undefined` types, check which OpenAPI version FastAPI is emitting (`app.openapi()["openapi"]`).
- Do not gitignore `src/types/api.d.ts`; commit it next to `openapi.json`.
- Every route needs `response_model=` or generated types show `unknown` for that operation.

## Checklist

- [ ] Every route has an explicit `response_model=` (not bare `dict`)
- [ ] `openapi.json` is committed in the repo root
- [ ] `src/types/api.d.ts` is generated and committed (not in `.gitignore`)
- [ ] `"gen:types"` script in `package.json`
- [ ] Frontend API client imports types from `components["schemas"]["…"]`, not hand-written
- [ ] CI step fails if `openapi.json` or `api.d.ts` are stale
- [ ] Pydantic model names are clear — they become TypeScript interface names
- [ ] Error response models are defined (`responses={4xx: {"model": ErrorResponse}}`)
