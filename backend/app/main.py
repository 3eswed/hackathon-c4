"""FastAPI application entry point."""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.services.database.mongodb import connect as mongo_connect
from app.services.database.mongodb import disconnect as mongo_disconnect
from app.services.database.mongodb import get_database
from app.services.database.redis_client import connect as redis_connect
from app.services.database.redis_client import disconnect as redis_disconnect
from app.services.database.redis_client import get_redis

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logging.getLogger().setLevel(settings.log_level)

    logger.info("Starting %s v%s", settings.app.name, settings.app.version)

    try:
        await mongo_connect()
    except Exception as exc:
        logger.warning("MongoDB connection failed (non-fatal): %s", exc)

    try:
        await redis_connect()
    except Exception as exc:
        logger.warning("Redis connection failed (non-fatal): %s", exc)

    yield

    await mongo_disconnect()
    await redis_disconnect()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app.name,
        version=settings.app.version,
        description=(
            "Scientific Protocol Generator — AI-powered end-to-end experiment planning. "
            "Three phases: hypothesis analysis, literature novelty check, "
            "and multi-agent protocol generation."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.app.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    @app.get("/health", tags=["Health"])
    async def health(response: Response) -> dict:
        # Probe both downstream stores so the status truthfully reflects whether
        # the API can serve traffic. If either is down the endpoint returns 503,
        # which makes /health usable as a real container/load-balancer probe.
        components: dict[str, str] = {}

        try:
            db = get_database()
            await db.command("ping")
            components["mongodb"] = "ok"
        except Exception as exc:
            components["mongodb"] = f"error: {exc}"

        try:
            redis = get_redis()
            await redis.ping()
            components["redis"] = "ok"
        except Exception as exc:
            components["redis"] = f"error: {exc}"

        all_ok = all(v == "ok" for v in components.values())
        if not all_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return {
            "status": "ok" if all_ok else "degraded",
            "version": settings.app.version,
            "components": components,
        }

    return app


app = create_app()
