"""Application configuration via Pydantic Settings.

All secrets/config are loaded from environment variables (or a local .env file).
Never hardcode secrets here.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings sourced from the environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- App metadata ---
    APP_NAME: str = "VitaLens"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # --- Core ---
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/vitalens"
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- Google OAuth (optional) ---
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    # --- Vision LLM (cheap model for all scans) ---
    VISION_PROVIDER: str = "gemini"  # gemini | openai | anthropic
    VISION_API_KEY: str = ""
    VISION_MODEL: str = "gemini-1.5-flash"

    # --- Nutrition database (USDA FoodData Central) ---
    USDA_FDC_API_KEY: str = ""

    # --- Object storage (meal images + retention) ---
    STORAGE_BUCKET: str = "vitalens-meals"
    STORAGE_ACCESS_KEY: str = ""
    STORAGE_SECRET_KEY: str = ""
    STORAGE_ENDPOINT_URL: str = ""
    STORAGE_REGION: str = "us-east-1"
    IMAGE_RETENTION_DAYS: int = 90

    # --- Payments (Stripe) ---
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_ID_PAID: str = ""

    # --- Tier limits ---
    FREE_TIER_DAILY_SCAN_CAP: int = 3

    # --- CORS ---
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
