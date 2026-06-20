"""SQLAlchemy models package.

Importing this module registers every model on ``Base.metadata`` so that
Alembic autogenerate and ``Base.metadata.create_all`` see the full schema.
"""

from app.models.base import SoftDeleteMixin, TimestampMixin
from app.models.consent import Consent
from app.models.daily_log import DailyLog
from app.models.food_item import FoodItem
from app.models.scan import Scan, ScanStatus
from app.models.subscription import Subscription, SubscriptionTier
from app.models.user import User

__all__ = [
    "TimestampMixin",
    "SoftDeleteMixin",
    "User",
    "Consent",
    "Subscription",
    "SubscriptionTier",
    "Scan",
    "ScanStatus",
    "FoodItem",
    "DailyLog",
]
