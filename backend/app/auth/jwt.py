"""JWT token creation/verification and password hashing.

Tokens are signed with ``settings.SECRET_KEY`` using ``settings.ALGORITHM``.
Passwords are hashed with bcrypt via passlib.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings

logger = logging.getLogger("vitalens.auth.jwt")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"


def hash_password(password: str) -> str:
    """Return a bcrypt hash of ``password``."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return ``True`` if ``plain_password`` matches ``hashed_password``."""
    return pwd_context.verify(plain_password, hashed_password)


def _create_token(data: dict, expires_delta: timedelta, token_type: str) -> str:
    """Encode a signed JWT with an expiry and a ``type`` claim."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode.update({"exp": expire, "type": token_type})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict) -> str:
    """Create a short-lived access token from ``data`` (must include ``sub``)."""
    return _create_token(
        data,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        ACCESS_TOKEN_TYPE,
    )


def create_refresh_token(data: dict) -> str:
    """Create a long-lived refresh token from ``data`` (must include ``sub``)."""
    return _create_token(
        data,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        REFRESH_TOKEN_TYPE,
    )


def verify_token(token: str, expected_type: str = ACCESS_TOKEN_TYPE) -> dict | None:
    """Decode and validate a JWT.

    Returns the decoded payload, or ``None`` if the token is invalid, expired,
    or of an unexpected ``type``.
    """
    try:
        payload: dict = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
    except JWTError as exc:
        logger.info("Token verification failed: %s", exc)
        return None

    if payload.get("type") != expected_type:
        logger.info(
            "Token type mismatch: expected %s, got %s",
            expected_type,
            payload.get("type"),
        )
        return None

    return payload
