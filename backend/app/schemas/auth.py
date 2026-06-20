"""Pydantic schemas for authentication and consent endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    """Payload for creating a new account."""

    model_config = {"protected_namespaces": ()}

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=100)
    # Optional consent opt-ins captured at registration time.
    data_processing_opt_in: bool = False
    model_training_opt_in: bool = False


class LoginRequest(BaseModel):
    """Payload for password login."""

    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    """Payload for exchanging a refresh token for a new access token."""

    refresh_token: str


class TokenResponse(BaseModel):
    """Issued access + refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class ConsentRequest(BaseModel):
    """Payload to record/update a user's consent opt-ins."""

    model_config = {"protected_namespaces": ()}

    data_processing_opt_in: bool
    model_training_opt_in: bool
    consent_version: str = Field(default="1.0", max_length=20)


class ConsentResponse(BaseModel):
    """Current consent state for a user."""

    data_processing_opt_in: bool
    model_training_opt_in: bool
    consent_version: str
    granted_at: datetime | None = None
    revoked_at: datetime | None = None

    model_config = {"from_attributes": True, "protected_namespaces": ()}


class UserResponse(BaseModel):
    """Public representation of a user, including tier and consent status."""

    id: int
    email: EmailStr
    full_name: str | None = None
    is_active: bool
    is_verified: bool
    created_at: datetime
    tier: str = "free"
    consent: ConsentResponse | None = None

    model_config = {"from_attributes": True}
