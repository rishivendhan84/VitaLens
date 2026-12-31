"""Request rate limits, applied as FastAPI dependencies.

Auth endpoints are limited per client IP and scans per user. Counters live in
process memory by default. When running several workers or containers, point
``RATE_LIMIT_STORAGE_URI`` at a shared Redis so they count together.

The client IP is only correct behind a proxy when uvicorn trusts that proxy's
``X-Forwarded-For`` header (see ``FORWARDED_ALLOW_IPS`` in docker-compose.yml).
"""

from __future__ import annotations

import logging
from typing import Callable

from fastapi import Depends, Request
from limits import parse
from limits.storage import storage_from_string
from limits.strategies import MovingWindowRateLimiter

from app.config import settings
from app.dependencies import get_current_user
from app.exceptions import RateLimitError
from app.models.user import User

logger = logging.getLogger("vitalens.rate_limit")

storage = storage_from_string(settings.RATE_LIMIT_STORAGE_URI)
_limiter = MovingWindowRateLimiter(storage)


def _hit(scope: str, limit: str, key: str) -> None:
    """Count one request and raise :class:`RateLimitError` once over the limit."""
    if not _limiter.hit(parse(limit), scope, key):
        logger.warning("Rate limit reached: scope=%s limit=%s", scope, limit)
        raise RateLimitError()


def limit_by_ip(scope: str, limit: str) -> Callable[[Request], None]:
    """Build a dependency that limits requests per client IP."""

    async def _dependency(request: Request) -> None:
        _hit(scope, limit, request.client.host if request.client else "unknown")

    return _dependency


def limit_by_user(scope: str, limit: str) -> Callable[..., None]:
    """Build a dependency that limits requests per authenticated user."""

    async def _dependency(user: User = Depends(get_current_user)) -> None:
        _hit(scope, limit, str(user.id))

    return _dependency
