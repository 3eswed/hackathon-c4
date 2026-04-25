"""FastAPI dependency injection."""
from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.database.mongodb import get_database
from app.services.database.redis_client import get_cache


def settings_dep() -> Settings:
    return get_settings()
