"""Authentication business logic: registration, login, token issuance."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.auth.jwt import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.exceptions import ConflictError, UnauthorizedError
from app.models.consent import Consent
from app.models.user import User
from app.schemas.auth import RegisterRequest, TokenResponse

logger = logging.getLogger("vitalens.services.auth")


def get_user_by_email(db: Session, email: str) -> User | None:
    """Return the user with ``email`` or ``None``."""
    return db.query(User).filter(User.email == email).first()


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Create a new user with a hashed password and a default consent row.

    Raises:
        ConflictError: if a user with the given email already exists.
    """
    if get_user_by_email(db, payload.email):
        logger.info("Registration rejected: email already exists")
        raise ConflictError("A user with this email already exists")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
    )
    user.consent = Consent(
        data_processing_opt_in=payload.data_processing_opt_in,
        model_training_opt_in=payload.model_training_opt_in,
        consent_version="1.0",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Registered new user id=%s", user.id)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Validate credentials and return the matching active user.

    Raises:
        UnauthorizedError: on unknown email, bad password, or inactive account.
    """
    user = get_user_by_email(db, email)
    if not user or not user.hashed_password:
        logger.info("Authentication failed: no password account for email")
        raise UnauthorizedError("Invalid email or password")
    if not verify_password(password, user.hashed_password):
        logger.info("Authentication failed: bad password for user id=%s", user.id)
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        logger.info("Authentication failed: inactive user id=%s", user.id)
        raise UnauthorizedError("Account is inactive")
    return user


def create_tokens_for_user(user: User) -> TokenResponse:
    """Issue an access + refresh token pair for ``user``."""
    subject = {"sub": str(user.id)}
    return TokenResponse(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )
