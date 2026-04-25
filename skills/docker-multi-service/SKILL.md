---
name: docker-multi-service
description: >-
  Compose a Docker multi-service stack with a FastAPI backend, Vite/React
  frontend, PostgreSQL, and Redis including healthchecks, correct startup
  ordering with depends_on conditions, and dev-mode hot-reload for the
  frontend. Use when containerising a full-stack application or setting up a
  local development environment with Docker Compose. Keywords: Docker Compose,
  docker, multi-service, healthcheck, depends_on, Vite, FastAPI, PostgreSQL,
  Redis, Dockerfile.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Docker Multi-Service Stack (FastAPI + React + Postgres + Redis)

## Stack overview

| Service | Image | Port |
|---|---|---|
| `postgres` | `postgres:16-alpine` | 5432 |
| `redis` | `redis:7-alpine` | 6379 |
| `backend` | Build from `./backend` | 8000 |
| `frontend` | Build from `./ui` | 5173 |

---

## 1 · `docker-compose.yml`

```yaml
services:

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: user
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: appdb
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U user -d appdb"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    command: redis-server --appendonly yes   # AOF persistence
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: ./backend/.env          # base config from file
    environment:                      # override for Docker hostnames
      DATABASE_URL: postgresql+asyncpg://user:pass@postgres:5432/appdb
      REDIS_URL: redis://redis:6379/0
    ports:
      - "8000:8000"
    volumes:
      # optional: bind-mount generated output directories so they survive restarts
      # - ./backend/outputs:/app/outputs
    depends_on:
      postgres:
        condition: service_healthy    # wait for DB to be ready
      redis:
        condition: service_healthy

  frontend:
    build:
      context: ./ui
      dockerfile: Dockerfile
    restart: unless-stopped
    environment:
      BACKEND_URL: http://backend:8000   # used by Vite proxy at runtime
    ports:
      - "5173:5173"
    volumes:
      - ./ui:/app
      - /app/node_modules             # preserve container node_modules
    depends_on:
      - backend

volumes:
  postgres_data:
  redis_data:
```

**Compose conventions:**
- `depends_on` with `condition: service_healthy` for DB/Redis before app starts.
- `environment` block overrides `DATABASE_URL` / `REDIS_URL` to use Compose service hostnames.
- Named volumes for DB/Redis data; bind-mount app source only where hot-reload needs it.

---

## 2 · Backend Dockerfile (`backend/Dockerfile`)

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Export prod requirements first (layer-cached until pyproject.toml changes)
COPY pyproject.toml uv.lock* README.md ./
RUN uv export --no-dev --frozen -o requirements.txt && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`README.md` must be copied if `pyproject.toml` references it (`readme = "README.md"`).

---

## 3 · Frontend Dockerfile (`ui/Dockerfile`)

```dockerfile
FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm install

COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host"]   # --host binds to 0.0.0.0
```

The `--host` flag is **required**; without it Vite only listens on `127.0.0.1` inside the container and the mapped port is unreachable from the host.

---

## 4 · Backend `.dockerignore`

```
__pycache__/
**/__pycache__/
*.pyc
.venv/
.env
*.egg-info/
dist/
.pytest_cache/
.ruff_cache/
```

Do **not** ignore `README.md` if `pyproject.toml` declares `readme = "README.md"` — the build will fail.

---

## 5 · Frontend `.dockerignore`

```
node_modules/
dist/
.env*
*.log
.DS_Store
coverage/
.nyc_output/
```

The `node_modules` anonymous volume in Compose means the container's installed packages are preserved even when the source bind-mount is active. The `.dockerignore` ensures `node_modules` from the host isn't copied into the build context.

---

## 6 · Vite proxy (dev container ↔ backend)

```typescript
// vite.config.ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: process.env.BACKEND_URL ?? "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
```

`BACKEND_URL` is injected by Compose at container start.  
In direct local dev (no Docker) it falls back to `http://localhost:8000`.  
Frontend code uses relative paths (`/api/...`) — no hardcoded host.

---

## 7 · Healthcheck pattern summary

| Service | Command |
|---|---|
| Postgres | `pg_isready -U <user> -d <db>` |
| Redis | `redis-cli ping` |
| Backend (optional) | `curl -f http://localhost:8000/health` |

Always set `interval`, `timeout`, and `retries`.  
Use `condition: service_healthy` in dependent services.

---

## Gotchas

- Vite's `--host` flag in `CMD ["npm", "run", "dev", "--", "--host"]` is **required** inside a container — without it, Vite binds only to `127.0.0.1` inside the container and the mapped port is unreachable from the host machine.
- Use `condition: service_healthy` (not just a service name) in `depends_on` — the simple form only waits for the container to start, not for Postgres or Redis to actually accept connections. Without the health condition, the backend crashes on startup 50% of the time.
- Override `DATABASE_URL` and `REDIS_URL` in the `environment` block even if they're already in `env_file` — the `environment` block takes priority and replaces `localhost` with Docker service hostnames (`postgres`, `redis`).
- The anonymous volume `/app/node_modules` in the frontend service prevents the host bind-mount from overwriting the container's installed packages with the host's (possibly incompatible) `node_modules`.

## Checklist

- [ ] DB and Redis have healthchecks; backend uses `condition: service_healthy`
- [ ] Connection strings overridden in `environment` block with Docker service hostnames
- [ ] Named volumes for stateful services (Postgres data, Redis AOF)
- [ ] Redis started with `--appendonly yes` for durability
- [ ] Backend Dockerfile: `uv export --frozen` → `pip install` (fast, reproducible)
- [ ] Frontend Dockerfile: `npm install` before `COPY .` (layer cache)
- [ ] Frontend CMD includes `--host` flag for Vite
- [ ] Frontend Compose volume: source bind-mount + anonymous `/app/node_modules`
- [ ] `BACKEND_URL` env var used in Vite config, not hardcoded
- [ ] `.dockerignore` files for both services
