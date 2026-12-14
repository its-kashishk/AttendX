"""
Centralised application settings.

Values come from (highest priority first):
  1. real environment variables
  2. backend/.env  (never committed; created by `python -m app.cli init-env`)
  3. the defaults below

The JWT secret has NO usable default. The application refuses to start when
SECRET_KEY is missing, too short, or one of the publicly known development
values that shipped with earlier versions of this project.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]          # .../backend
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "attendance.db"
ENV_FILE = BACKEND_DIR / ".env"

# Secrets that have appeared in this repository's history or examples.
KNOWN_INSECURE_SECRETS = {
    "dev-secret-key-change-in-production-min-32-chars-long",
    "REPLACE_WITH_32_PLUS_RANDOM_CHARS__USE_openssl_rand_base64_32",
    "changeme",
    "secret",
    "",
}


class ConfigError(RuntimeError):
    """Raised when configuration is unsafe or invalid. Message is safe to print."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"            # development | production | test
    SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    DATABASE_URL: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    BACKUP_DIR: str = str((BACKEND_DIR / "backups").as_posix())

    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    APP_TIMEZONE: str = "Asia/Kolkata"

    LOGIN_MAX_FAILURES: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # Recognition defaults (runtime values are persisted in the app_settings table)
    RECOGNITION_THRESHOLD: float = 0.42
    LOW_ATTENDANCE_THRESHOLD: float = 75.0
    # Versioned, hash-bound calibration artifact. Missing/invalid => no automatic attendance.
    RECOGNITION_CALIBRATION_PATH: str = str((BACKEND_DIR / "calibration" / "recognition_calibration.json").as_posix())

    MAX_UPLOAD_SIZE_MB: int = 50
    # Rejects obviously oversized bodies before they reach a handler. Per-endpoint
    # limits still apply (CCTV uploads stream to disk with their own check).
    MAX_REQUEST_SIZE_MB: int = 64
    TEMP_UPLOAD_DIR: str = str((BACKEND_DIR / "temp_uploads").as_posix())

    # Unknown-face logging (metadata only; no images or embeddings are stored).
    UNKNOWN_FACE_RETENTION_DAYS: int = 30
    UNKNOWN_FACE_COOLDOWN_SECONDS: int = 30

    @field_validator("APP_ENV")
    @classmethod
    def _env(cls, v: str) -> str:
        v = (v or "development").strip().lower()
        if v not in {"development", "production", "test"}:
            raise ValueError("APP_ENV must be development, production or test")
        return v

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def _expiry(cls, v: int) -> int:
        if not 5 <= v <= 24 * 60:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 1440")
        return v

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def sqlite_path(self) -> Path | None:
        if not self.is_sqlite:
            return None
        raw = self.DATABASE_URL.split("sqlite:///", 1)[-1]
        if raw in ("", ":memory:"):
            return None
        p = Path(raw)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    def validate_secret(self) -> None:
        s = self.SECRET_KEY or ""
        if s in KNOWN_INSECURE_SECRETS:
            raise ConfigError(
                "SECRET_KEY is missing or uses a publicly known default. "
                "Run:  python -m app.cli init-env   (inside the backend folder) "
                "to create backend/.env with a freshly generated secret."
            )
        if len(s) < 32:
            raise ConfigError("SECRET_KEY must be at least 32 characters long.")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_secret()
    return settings


def get_settings_unvalidated() -> Settings:
    """Used only by the CLI (e.g. init-env) before a secret exists."""
    return Settings()
