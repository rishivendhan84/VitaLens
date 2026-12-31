"""Shared FastAPI dependencies.

``get_db`` provides a request-scoped SQLAlchemy session built from
``SessionLocal`` (defined in ``app.database``, owned by DATABASE-AGENT).
``get_current_user`` decodes the bearer JWT and loads the authenticated
``User`` from the database.
"""

from __future__ import annotations

from typing import Generator

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.auth.jwt import verify_token
from app.database import SessionLocal
from app.exceptions import UnauthorizedError
from app.models.user import User

# tokenUrl points at the login endpoint; used by Swagger's auth flow.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed after the request."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the authenticated user from a bearer access token.

    Decodes the JWT via :func:`app.auth.jwt.verify_token`, then loads the
    corresponding active :class:`User`. Raises :class:`UnauthorizedError` if the
    token is missing/invalid or the user cannot be found / is inactive.
    """
    if not token:
        raise UnauthorizedError("Not authenticated")

    payload = verify_token(token)
    if payload is None:
        raise UnauthorizedError("Invalid or expired token")

    subject = payload.get("sub")
    if subject is None:
        raise UnauthorizedError("Invalid token payload")

    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        raise UnauthorizedError("Invalid token subject")

    # Loaded together because /auth/me returns both with the user.
    user = (
        db.query(User)
        .options(joinedload(User.subscription), joinedload(User.consent))
        .filter(User.id == user_id)
        .one_or_none()
    )
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    return user
