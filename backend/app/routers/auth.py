"""Authentication endpoints: register, login, refresh, and current-user."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.jwt import (
    create_access_token,
    create_refresh_token,
    verify_token,
)
from app.config import settings
from app.dependencies import get_current_user, get_db
from app.exceptions import UnauthorizedError
from app.models.user import User
from app.rate_limit import limit_by_ip
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service

logger = logging.getLogger("vitalens.routers.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_response(user: User) -> UserResponse:
    """Build a UserResponse including subscription tier and consent state."""
    tier = user.subscription.tier.value if user.subscription else "free"
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        created_at=user.created_at,
        tier=tier,
        consent=user.consent,
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip("register", settings.RATE_LIMIT_REGISTER))],
)
async def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a new account with a default consent record."""
    user = auth_service.register_user(db, payload)
    return _to_user_response(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(limit_by_ip("login", settings.RATE_LIMIT_LOGIN))],
)
async def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email + password and return access/refresh tokens."""
    user = auth_service.authenticate_user(db, payload.email, payload.password)
    return auth_service.create_tokens_for_user(user)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(limit_by_ip("refresh", settings.RATE_LIMIT_REFRESH))],
)
async def refresh(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Exchange a valid refresh token for a fresh access/refresh token pair."""
    token_payload = verify_token(payload.refresh_token, expected_type="refresh")
    if token_payload is None:
        raise UnauthorizedError("Invalid or expired refresh token")

    subject = token_payload.get("sub")
    if subject is None:
        raise UnauthorizedError("Invalid token payload")

    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        raise UnauthorizedError("Invalid token subject")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    return TokenResponse(
        access_token=create_access_token({"sub": str(user.id)}),
        refresh_token=create_refresh_token({"sub": str(user.id)}),
    )


@router.get("/me", response_model=UserResponse)
async def me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Return the current user with subscription tier and consent status."""
    return _to_user_response(current_user)
