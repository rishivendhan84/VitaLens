"""VitaLens FastAPI application entrypoint.

Wires up CORS, exception handlers, logging-based startup, and a health check.
Module routers are included in Phase 2.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings
from app.exceptions import register_exception_handlers
from app.services.http_utils import close_shared_client

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("vitalens")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan: log startup/shutdown."""
    logger.info(
        "Starting %s v%s (env=%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    yield
    await close_shared_client()
    logger.info("Shutting down %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

# --- Routers ---
# Each router declares its own prefix (/auth, /consent, /api/scans, /api/diary,
# /api/billing), so they are included without an additional prefix.
from app.routers import auth, billing, consent, diary, scans  # noqa: E402

app.include_router(auth.router)
app.include_router(consent.router)
app.include_router(scans.router)
app.include_router(diary.router)
app.include_router(billing.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Liveness/readiness probe."""
    return {"status": "healthy", "service": settings.APP_NAME}
