---
name: sqlalchemy-async-postgres
description: >-
  Configure async SQLAlchemy 2.0 with PostgreSQL in FastAPI including async
  engine, session factory, Depends injection, declarative models with
  Postgres-specific types (UUID, JSONB, timestamptz), and a functional
  repository pattern. Use when building the data layer for a new FastAPI +
  PostgreSQL application or upgrading from sync SQLAlchemy. Keywords:
  SQLAlchemy, async, PostgreSQL, ORM, repository, JSONB, asyncpg, session,
  models, database.
metadata:
  author: mo
  version: "1.0"
---

# Skill: SQLAlchemy Async + PostgreSQL (FastAPI)

## Folder layout

```
app/
├── db/
│   ├── engine.py       ← async engine + session factory + FastAPI dependency
│   ├── models.py       ← declarative ORM models
│   └── repository.py   ← async query functions (no ORM classes, just functions)
└── core/
    └── config.py       ← DATABASE_URL
```

---

## 1 · Config (`app/core/config.py`)

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Must use async driver: postgresql+asyncpg://
    database_url: str = "postgresql+asyncpg://user:pass@localhost:5432/db"
```

---

## 2 · Engine & session factory (`app/db/engine.py`)

```python
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from app.core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=not settings.is_production,   # SQL logs in dev only
    pool_pre_ping=True,                # drop stale connections
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,            # avoid lazy-load after commit
)
```

---

## 3 · FastAPI session dependency (`app/db/engine.py`, continued)

```python
from collections.abc import AsyncGenerator
from fastapi import Depends

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

Inject in routes with `db: AsyncSession = Depends(get_db)`.

---

## 4 · Models (`app/db/models.py`)

Use **SQLAlchemy 2.0 style** with `Mapped` and `mapped_column`.

```python
import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

# Replace "User" / "Item" with your actual domain entities
class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    items: Mapped[list["Item"]] = relationship(
        "Item",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Item.created_at",
    )

class Item(Base):
    __tablename__ = "items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata: Mapped[dict] = mapped_column(JSONB, nullable=True)  # use JSONB not JSON
```

**PostgreSQL-specific types to prefer:**
| Python | SQLAlchemy column type |
|---|---|
| `uuid.UUID` | `UUID(as_uuid=True)` |
| `dict / list` | `JSONB` (indexed, not `JSON`) |
| timezone-aware `datetime` | `DateTime(timezone=True)` |
| `date` | `DATE` |

---

## 5 · Repository pattern (`app/db/repository.py`)

Plain async functions that receive `AsyncSession` — no class, no inheritance.

```python
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.db.models import User, Item

async def list_users(db: AsyncSession) -> list[User]:
    # selectinload avoids N+1 for eager-loaded relationships
    result = await db.execute(
        select(User).options(selectinload(User.items))
    )
    return list(result.scalars().all())

async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.items))
    )
    return result.scalar_one_or_none()

async def create_user(db: AsyncSession, name: str) -> User:
    user = User(name=name)
    db.add(user)
    await db.flush()          # get generated id without committing
    return user
```

**Idempotent insert pattern** (skip exact duplicates, always insert distinct rows):

```python
async def upsert_items(db: AsyncSession, rows: list[dict]) -> None:
    for row in rows:
        exists = await db.execute(
            select(Item).where(
                Item.user_id == row["user_id"],
                Item.title == row["title"],
                Item.metadata == row["metadata"],
            )
        )
        if exists.scalar_one_or_none():
            continue          # exact duplicate — skip
        db.add(Item(**row))
    await db.flush()
```

---

## 6 · Table creation at startup (`app/main.py`)

```python
from contextlib import asynccontextmanager
from app.db.engine import engine
from app.db.models import Base

@asynccontextmanager
async def lifespan(app):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
```

For production, use **Alembic** migrations instead of `create_all`.

---

## 7 · Environment variables

| Variable | Example | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@postgres:5432/db` | Must use `asyncpg` driver |

In `docker-compose.yml` override the `localhost` default to the service name:

```yaml
environment:
  DATABASE_URL: postgresql+asyncpg://user:pass@postgres:5432/db
```

---

## Dependencies

```toml
# pyproject.toml
"sqlalchemy[asyncio]>=2.0",
"asyncpg",
```

---

## Gotchas

- `expire_on_commit=False` is **critical** — without it, accessing any model attribute after `session.commit()` triggers a lazy-load, which raises `MissingGreenlet: greenlet_spawn has not been called` in an async context. This is the most common SQLAlchemy async mistake.
- The database URL **must** use the `postgresql+asyncpg://` scheme — using `postgresql://` (the sync psycopg2 driver) causes a `SADeprecationWarning` at best and silently blocks the event loop at worst.
- `selectinload` is required for related collections — do not use `lazy="dynamic"` or default lazy loading. Accessing `user.items` outside an active session raises `DetachedInstanceError` in async.
- `db.flush()` writes SQL to the transaction without committing — use it when you need generated IDs (e.g. `user.id`) before the transaction closes. `db.commit()` is handled by the `get_db()` dependency, not by the repository.

## Checklist

- [ ] `DATABASE_URL` uses `postgresql+asyncpg://`
- [ ] `pool_pre_ping=True` on engine
- [ ] `expire_on_commit=False` on session factory
- [ ] All models use `Mapped[]` / `mapped_column` (2.0 style)
- [ ] `JSONB` not `JSON` for dict columns
- [ ] `DateTime(timezone=True)` for timestamps
- [ ] Relationships use `cascade="all, delete-orphan"` where appropriate
- [ ] Eager-load with `selectinload` to avoid N+1 queries
- [ ] Repository functions receive `AsyncSession` as parameter (no global state)
- [ ] `get_db()` dependency commits on success, rolls back on exception
- [ ] `flush()` used inside transactions to get generated IDs before commit
