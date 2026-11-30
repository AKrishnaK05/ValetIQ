"""Application configuration loaded from environment variables with production safety checks."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_SECRET_PREFIX = "dev-"
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT / ".env"), str(_BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "ValetIQ"
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "dev-secret-change-in-production-valetiq-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    DATABASE_URL: str = "sqlite+aiosqlite:///./valetiq_dev.db"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    REDIS_URL: str = "redis://localhost:6379/0"

    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_LOGIN_PER_MIN: int = 20
    RATE_LIMIT_OTP_PER_MIN: int = 15

    NOTIFICATION_CHANNEL: str = "IN_APP"
    PUBLIC_BASE_URL: str = ""

    OTP_LENGTH: int = 6
    OTP_TTL_SECONDS: int = 600
    OTP_MAX_ATTEMPTS: int = 5
    OTP_HMAC_SECRET: str = "dev-otp-hmac-secret-change-in-production"

    LOCAL_MEDIA_DIR: str = "./uploads"
    MAX_PHOTO_SIZE_BYTES: int = 5 * 1024 * 1024

    ML_SERVICE_URL: str = "http://localhost:8001"
    ML_INFERENCE_TIMEOUT_MS: int = 150
    ML_ENABLED: bool = True

    ENABLE_BACKGROUND_WORKERS: bool = False
    REMINDER_POLL_INTERVAL_SEC: int = 15

    def ensure_media_dir(self) -> Path:
        path = Path(self.LOCAL_MEDIA_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def validate_production_safety(self) -> None:
        if self.APP_ENV.lower() != "production":
            return
        if self.SECRET_KEY.startswith(DEV_SECRET_PREFIX) or len(self.SECRET_KEY) < 32:
            raise RuntimeError("Production startup blocked: strong SECRET_KEY (>=32 chars) is required.")
        if self.OTP_HMAC_SECRET.startswith(DEV_SECRET_PREFIX) or len(self.OTP_HMAC_SECRET) < 24:
            raise RuntimeError("Production startup blocked: strong OTP_HMAC_SECRET is required.")
        if "*" in self.CORS_ORIGINS:
            raise RuntimeError("Production startup blocked: wildcard '*' in CORS_ORIGINS is disallowed.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
