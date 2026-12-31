"""Pytest fixtures for the VitaLens backend suite.

Key responsibilities:

* Set required environment variables BEFORE ``app`` (and thus ``app.config``)
  is imported, so importing the FastAPI app under test never depends on a real
  ``.env`` or live infrastructure.
* Stand up an in-memory SQLite database (``StaticPool`` so every connection
  shares the same in-memory DB) and create all tables from ``Base.metadata``.
* Override ``app.dependencies.get_db`` (the seam every router/dependency uses)
  so requests run against the test session.
* Provide a registered + authenticated user fixture returning bearer headers.
* Provide monkeypatch-style fixtures for the external seams (vision LLM, USDA
  nutrition, Stripe) so no test ever touches the network.
"""

from __future__ import annotations

import os
from typing import Iterator

import pytest

# --------------------------------------------------------------------------- #
# Environment MUST be configured before importing the app / its config.       #
# --------------------------------------------------------------------------- #
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("REFRESH_TOKEN_EXPIRE_DAYS", "7")
os.environ.setdefault("DATABASE_URL", "sqlite://")  # overridden by the test engine
os.environ.setdefault("FREE_TIER_DAILY_SCAN_CAP", "3")
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_dummy")
os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "whsec_test_dummy")
os.environ.setdefault("STRIPE_PRICE_ID_PAID", "price_test_dummy")
os.environ.setdefault("VISION_API_KEY", "test-vision-key")
os.environ.setdefault("USDA_FDC_API_KEY", "test-usda-key")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

# Make the Postgres-only JSONB column render as JSON on SQLite so
# ``Base.metadata.create_all`` and inserts work under the test backend.
from sqlalchemy.ext.compiler import compiles  # noqa: E402


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):  # noqa: ANN001, ANN201
    """Render JSONB as JSON when targeting SQLite."""
    return "JSON"


from fastapi.testclient import TestClient  # noqa: E402

# --------------------------------------------------------------------------- #
# Password hashing shim.                                                       #
# passlib's bcrypt backend probe is incompatible with bcrypt >= 5 (it raises   #
# "password cannot be longer than 72 bytes" during backend detection). Replace #
# the shared CryptContext's hash/verify with direct ``bcrypt`` calls so every  #
# code path (services + fixtures) gets a working, deterministic hasher.        #
# --------------------------------------------------------------------------- #
import bcrypt as _bcrypt  # noqa: E402

import app.auth.jwt as _jwt_module  # noqa: E402


def _bcrypt_hash(password: str) -> str:
    secret = password.encode("utf-8")[:72]
    return _bcrypt.hashpw(secret, _bcrypt.gensalt()).decode("ascii")


def _bcrypt_verify(plain: str, hashed: str) -> bool:
    try:
        return _bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("ascii"))
    except (ValueError, TypeError):
        return False


_jwt_module.pwd_context.hash = _bcrypt_hash  # type: ignore[assignment]
_jwt_module.pwd_context.verify = _bcrypt_verify  # type: ignore[assignment]

import app.models  # noqa: E402,F401  (registers all models on Base.metadata)
from app.auth.jwt import hash_password  # noqa: E402
from app.database import Base  # noqa: E402
from app.dependencies import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.subscription import Subscription, SubscriptionTier  # noqa: E402
from app.models.user import User  # noqa: E402

# --------------------------------------------------------------------------- #
# Test database engine                                                         #
# --------------------------------------------------------------------------- #
TEST_DB_URL = "sqlite://"

engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=engine
)


@pytest.fixture(autouse=True)
def _clear_nutrition_cache() -> Iterator[None]:
    """Reset the process-wide nutrition lookup cache around every test."""
    from app.services.nutrition_service import clear_nutrition_cache

    clear_nutrition_cache()
    yield
    clear_nutrition_cache()


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> Iterator[None]:
    """Start every test with fresh rate-limit counters."""
    from app.rate_limit import storage

    storage.reset()
    yield


@pytest.fixture
def db() -> Iterator[Session]:
    """Provide a clean schema + session for each test, dropping tables after."""
    Base.metadata.create_all(bind=engine)
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """A TestClient whose ``get_db`` dependency yields the test session.

    The router/dependency layer resolves ``get_db`` from ``app.dependencies``,
    so that is the single override point.
    """

    def _override_get_db() -> Iterator[Session]:
        try:
            yield db
        finally:
            # Session lifecycle is owned by the ``db`` fixture.
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------------- #
# User / auth fixtures                                                         #
# --------------------------------------------------------------------------- #
TEST_USER_EMAIL = "tester@example.com"
TEST_USER_PASSWORD = "password123"


@pytest.fixture
def test_user(db: Session) -> User:
    """Create and persist a free-tier user with a known password."""
    user = User(
        email=TEST_USER_EMAIL,
        hashed_password=hash_password(TEST_USER_PASSWORD),
        full_name="Test User",
        is_active=True,
    )
    user.subscription = Subscription(tier=SubscriptionTier.free)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def auth_headers(client: TestClient, test_user: User) -> dict[str, str]:
    """Log the test user in via the API and return bearer auth headers."""
    resp = client.post(
        "/auth/login",
        json={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def consenting_headers(
    client: TestClient, auth_headers: dict[str, str]
) -> dict[str, str]:
    """The test user's headers after opting in to data processing only."""
    resp = client.post(
        "/consent/",
        headers=auth_headers,
        json={"data_processing_opt_in": True, "model_training_opt_in": False},
    )
    assert resp.status_code == 200, resp.text
    return auth_headers


@pytest.fixture
def paid_user(db: Session) -> User:
    """Create a paid-tier user (for unlimited-quota scenarios)."""
    user = User(
        email="paid@example.com",
        hashed_password=hash_password(TEST_USER_PASSWORD),
        full_name="Paid User",
        is_active=True,
    )
    user.subscription = Subscription(
        tier=SubscriptionTier.paid, status="active"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def paid_auth_headers(client: TestClient, paid_user: User) -> dict[str, str]:
    """Bearer auth headers for the paid-tier user."""
    resp = client.post(
        "/auth/login",
        json={"email": "paid@example.com", "password": TEST_USER_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------- #
# External-service seams (no network)                                          #
# --------------------------------------------------------------------------- #
@pytest.fixture
def mock_vision(monkeypatch: pytest.MonkeyPatch):
    """Patch ``VisionService.identify_foods`` to return deterministic foods.

    Returns the list of foods used, so tests can assert against it. Override by
    passing a different list via ``mock_vision.foods`` is not supported; instead
    use the lower-level seam if a custom payload is required.
    """
    from app.services.vision_service import IdentifiedFood
    from app.services import vision_service as vision_module

    foods = [
        IdentifiedFood(name="grilled chicken", estimated_portion=1.0),
        IdentifiedFood(name="white rice", estimated_portion=2.0),
    ]

    async def _fake_identify(self, image_bytes, mime_type="image/jpeg"):  # noqa: ANN001
        return foods

    monkeypatch.setattr(
        vision_module.VisionService, "identify_foods", _fake_identify
    )
    return foods


@pytest.fixture
def mock_nutrition(monkeypatch: pytest.MonkeyPatch):
    """Patch ``NutritionService.lookup`` to return deterministic base macros."""
    from app.services.nutrition_service import NutritionMacros
    from app.services import nutrition_service as nutrition_module

    table = {
        "grilled chicken": NutritionMacros(
            fdc_id="1001",
            base_calories=165.0,
            base_protein=31.0,
            base_carbs=0.0,
            base_fat=3.6,
        ),
        "white rice": NutritionMacros(
            fdc_id="2002",
            base_calories=130.0,
            base_protein=2.7,
            base_carbs=28.0,
            base_fat=0.3,
        ),
    }

    async def _fake_lookup(self, food_name):  # noqa: ANN001
        return table.get(food_name.strip().lower(), NutritionMacros.empty())

    monkeypatch.setattr(
        nutrition_module.NutritionService, "lookup", _fake_lookup
    )
    return table


@pytest.fixture
def mock_stripe(monkeypatch: pytest.MonkeyPatch):
    """Patch the Stripe seam wrappers in ``billing_service`` (no network).

    Patches customer creation, checkout/portal session creation, and webhook
    event construction. The webhook constructor accepts any payload and returns
    a parsed event built from the (JSON) payload body so success-path webhook
    handling can be exercised without a real signature.
    """
    import json

    from app.services import billing_service

    monkeypatch.setattr(
        billing_service, "_create_customer", lambda email, user_id: "cus_test_123"
    )
    monkeypatch.setattr(
        billing_service,
        "_create_checkout_session",
        lambda customer_id, success_url, cancel_url: {
            "id": "cs_test_123",
            "url": "https://checkout.stripe.test/session/cs_test_123",
        },
    )
    monkeypatch.setattr(
        billing_service,
        "_create_portal_session",
        lambda customer_id, return_url: {
            "id": "bps_test_123",
            "url": "https://billing.stripe.test/session/bps_test_123",
        },
    )

    def _fake_construct_event(payload: bytes, sig_header: str):
        # The real seam verifies the signature; tests for the success path use a
        # sentinel signature. Bad-signature behaviour is covered by a dedicated
        # test that does NOT use this fixture.
        return json.loads(payload)

    monkeypatch.setattr(
        billing_service, "_construct_event", _fake_construct_event
    )
    return billing_service
