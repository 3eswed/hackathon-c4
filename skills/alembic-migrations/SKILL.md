---
name: alembic-migrations
description: >-
  Configure and run Alembic schema migrations for an async SQLAlchemy +
  PostgreSQL FastAPI app. Use when evolving a live database schema, replacing
  create_all() with versioned migrations, or safely adding, renaming, or
  removing columns and tables. Keywords: alembic, migrations, database schema,
  schema change, SQLAlchemy, upgrade, downgrade, create_all.
metadata:
  author: mo
  version: "1.0"
---

# Skill: Database Migrations with Alembic (SQLAlchemy Async)

## Folder layout

```
backend/
├── alembic/
│   ├── env.py              ← async-aware migration runner
│   ├── script.py.mako      ← migration file template
│   └── versions/
│       ├── 001_initial.py
│       └── 002_add_index.py
├── alembic.ini             ← Alembic config (DB URL placeholder)
└── app/
    └── db/
        └── models.py       ← SQLAlchemy models (source of truth)
```

---

## 1 · Install

```toml
# pyproject.toml
"alembic>=1.13",
```

---

## 2 · Initialise (one-time)

```bash
alembic init alembic
```

---

## 3 · `alembic.ini` — placeholder URL

```ini
[alembic]
script_location = alembic
# Do NOT hardcode the real URL here.
# It is overridden at runtime in env.py via the DATABASE_URL env var.
sqlalchemy.url = driver://user:pass@localhost/dbname
```

---

## 4 · `alembic/env.py` — async-aware runner

This is the critical file. The default generated `env.py` is synchronous — replace it with the async version.

```python
import asyncio
from logging.config import fileConfig

from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy import pool

from alembic import context

# Import your models' Base so Alembic can diff against them
from app.db.models import Base
from app.core.config import settings

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

# Point Alembic at the actual database URL from the environment
config.set_main_option("sqlalchemy.url", settings.database_url)

# Provide the metadata so --autogenerate works
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,   # no pool needed for migrations
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
```

---

## 5 · Everyday workflow

### Create a migration after changing a model

```bash
# Auto-generate a migration by diffing models vs the DB:
alembic revision --autogenerate -m "add user email index"

# Always review the generated file before running it!
# Auto-generate misses some things (e.g. CHECK constraints, partial indexes).
```

### Apply migrations

```bash
# Upgrade to the latest version:
alembic upgrade head

# Upgrade one step at a time:
alembic upgrade +1
```

### Roll back

```bash
# Downgrade one step:
alembic downgrade -1

# Downgrade to a specific revision:
alembic downgrade 001
```

### Check current state

```bash
alembic current     # which revision the DB is at
alembic history     # full list of revisions
```

---

## 6 · Run migrations on app startup

For simple deployments, run migrations automatically when the app starts:

```python
# app/main.py
import subprocess
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    # Run pending migrations before opening connections
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    await open_db()
    await open_redis()
    yield
    await close_redis()
    await close_db()
```

Production: run `alembic upgrade head` once per deploy (migration job or single leader), not from every app replica on startup.

---

## 7 · A well-written migration file

```python
# alembic/versions/002_add_email_index.py
"""add email index to users

Revision ID: b3f4a1e2c5d6
Revises: a1b2c3d4e5f6
Create Date: 2026-01-01 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "b3f4a1e2c5d6"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_users_email", "users", ["email"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_email", table_name="users")
```

Every migration must implement both `upgrade()` and `downgrade()`.

---

## Rules

- **Never** use `create_all()` in production — use `alembic upgrade head`.
- **Always review** auto-generated migrations before applying — `--autogenerate` is a starting point, not a final answer.
- Every migration must have a working `downgrade()`.
- Migrations run in the deploy pipeline, not per-request.
- Never edit a migration file that has already been applied to any environment.

---

## Gotchas

- `alembic init` generates a **synchronous** `env.py` — it will fail silently or with a `greenlet` error on an async engine. Always replace the generated `env.py` with the async version shown in section 4.
- `--autogenerate` does **not** detect: `CHECK` constraints, partial indexes, custom PostgreSQL types, sequence changes, or column server defaults defined with `text()`. Always review generated migration files before running them.
- Never edit a migration file that has been applied to any environment — Alembic uses the file's `revision` ID as a key. Changing the content after the fact causes checksum mismatches and breaks `alembic current`.
- Do not run `alembic upgrade head` inside `asyncio.run()` — Alembic's runner already calls `asyncio.run()` internally via `env.py`. Nesting them raises `RuntimeError: This event loop is already running`.

## Checklist

- [ ] `alembic` installed
- [ ] `alembic/env.py` replaced with async version
- [ ] `config.set_main_option("sqlalchemy.url", settings.database_url)` in `env.py`
- [ ] `target_metadata = Base.metadata` set so `--autogenerate` works
- [ ] All migration files have both `upgrade()` and `downgrade()`
- [ ] Auto-generated migrations reviewed before committing
- [ ] `create_all()` removed from startup code (or kept only for test environments)
- [ ] `alembic upgrade head` runs before the app starts in production
