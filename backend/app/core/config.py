"""Application configuration loaded from environment variables with production safety checks."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


DEV_SECRET_PREFIX = "dev-"
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent


class DeploymentConfigurationError(RuntimeError):
    """A safe-to-report deployment configuration error."""


def _strong_secret(value: str | None, minimum: int) -> bool:
    secret = (value or "").strip()
    return len(secret) >= minimum and not secret.lower().startswith(
        (DEV_SECRET_PREFIX, "replace-", "change-", "changeme", "valetiq_local")
    )


def _is_https_origin(value: str) -> bool:
    try:
        url = urlsplit(value)
        return (
            url.scheme == "https" and bool(url.hostname)
            and not url.username and not url.password
            and url.path in ("", "/") and not url.query and not url.fragment
        )
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT / ".env"), str(_BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        hide_input_in_errors=True,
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
    REDIS_MODE: Literal["server", "memory"] = "server"

    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_LOGIN_PER_MIN: int = 20
    RATE_LIMIT_OTP_PER_MIN: int = 15

    NOTIFICATION_CHANNEL: str = "IN_APP"
    PUBLIC_BASE_URL: str = ""

    OTP_LENGTH: int = 6
    OTP_TTL_SECONDS: int = 600
    OTP_MAX_ATTEMPTS: int = 5
    OTP_HMAC_SECRET: str = "dev-otp-hmac-secret-change-in-production"
    CUSTOMER_FEEDBACK_HOURS: int = 48
    VALET_MAX_ACTIVE_ASSIGNMENTS: int = 3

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
        if not _strong_secret(self.SECRET_KEY, 32):
            raise DeploymentConfigurationError("Production startup blocked: strong SECRET_KEY (>=32 chars) is required.")
        if not _strong_secret(self.OTP_HMAC_SECRET, 24):
            raise DeploymentConfigurationError("Production startup blocked: strong OTP_HMAC_SECRET (>=24 chars) is required.")
        if "*" in self.CORS_ORIGINS:
            raise DeploymentConfigurationError("Production startup blocked: wildcard '*' in CORS_ORIGINS is disallowed.")

    def validate_deployment(self) -> None:
        if self.APP_ENV.lower() not in {"development", "test", "production"}:
            raise DeploymentConfigurationError("APP_ENV must be development, test or production.")
        self.validate_production_safety()
        if self.REDIS_MODE == "memory" and self.APP_ENV.lower() not in {"development", "test"}:
            raise DeploymentConfigurationError("REDIS_MODE=memory is available only in development and test.")
        if self.APP_ENV.lower() != "production":
            return
        if not self.RATE_LIMIT_ENABLED:
            raise DeploymentConfigurationError("Production requires RATE_LIMIT_ENABLED=true.")
        try:
            database = make_url(self.DATABASE_URL)
            database_ok = (
                database.drivername == "postgresql+asyncpg" and database.host and database.database
                and database.username and _strong_secret(database.password, 16)
            )
        except (ArgumentError, ValueError):
            database_ok = False
        if not database_ok:
            raise DeploymentConfigurationError("Production requires a PostgreSQL DATABASE_URL with a strong password.")
        try:
            redis = urlsplit(self.REDIS_URL)
            redis_ok = (
                redis.scheme in {"redis", "rediss"} and redis.hostname
                and _strong_secret(unquote(redis.password or ""), 16)
            )
        except ValueError:
            redis_ok = False
        if not redis_ok:
            raise DeploymentConfigurationError("Production requires an authenticated REDIS_URL with a strong password.")
        if not _is_https_origin(self.PUBLIC_BASE_URL):
            raise DeploymentConfigurationError("Production requires PUBLIC_BASE_URL to be an HTTPS origin.")
        if any(not _is_https_origin(origin) for origin in self.CORS_ORIGINS):
            raise DeploymentConfigurationError("Production CORS_ORIGINS must contain HTTPS origins.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
