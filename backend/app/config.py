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

    # --- Vision LLM (cheap model for free-tier scans) ---
    VISION_PROVIDER: str = "gemini"  # gemini | openai | anthropic
    VISION_API_KEY: str = ""
    VISION_MODEL: str = "gemini-1.5-flash"

    # --- Vision LLM premium tier (paid scans; falls back to the cheap model
    # when VISION_MODEL_PREMIUM is unset so a single-key setup keeps working) ---
    VISION_PROVIDER_PREMIUM: str = ""  # empty => same as VISION_PROVIDER
    VISION_API_KEY_PREMIUM: str = ""  # empty => same as VISION_API_KEY
    VISION_MODEL_PREMIUM: str = ""  # empty => premium tier disabled

    # --- Vision image preprocessing (latency + token cost) ---
    VISION_MAX_IMAGE_DIM: int = 1280  # longest edge sent to the vision LLM
    VISION_JPEG_QUALITY: int = 85

    # --- Nutrition data (primary provider + USDA fallback) ---
    NUTRITION_PROVIDER: str = "usda"  # usda | nutritionix
    USDA_FDC_API_KEY: str = ""
    NUTRITIONIX_APP_ID: str = ""
    NUTRITIONIX_API_KEY: str = ""
    NUTRITION_CACHE_TTL_SECONDS: int = 21600  # 6h shared lookup cache
    NUTRITION_CACHE_MAX_ENTRIES: int = 4096

    # --- External HTTP resilience ---
    EXTERNAL_MAX_RETRIES: int = 2  # retries on 429/5xx/transport errors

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

    # --- Rate limits (auth per IP, scans per user) ---
    RATE_LIMIT_LOGIN: str = "10/minute"
    RATE_LIMIT_REGISTER: str = "5/minute"
    RATE_LIMIT_REFRESH: str = "30/minute"
    RATE_LIMIT_SCAN: str = "10/minute"
    RATE_LIMIT_STORAGE_URI: str = "memory://"  # redis://... for several workers

    # --- CORS ---
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
