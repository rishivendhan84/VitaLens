"""User model: the root account entity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    pass


class User(Base, TimestampMixin):
    """A registered VitaLens account."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=True)
    full_name = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    # NULL for password accounts; e.g. "google" for OAuth sign-ups.
    oauth_provider = Column(String(50), nullable=True)

    # Relationships
    subscription = relationship(
        "Subscription",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    consent = relationship(
        "Consent",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    scans = relationship(
        "Scan",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    daily_logs = relationship(
        "DailyLog",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
