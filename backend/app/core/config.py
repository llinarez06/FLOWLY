"""Application settings loaded from environment variables.

All configuration flows through this module — no direct os.environ reads
elsewhere in the codebase. Secrets are validated at startup so the app
refuses to boot if a required value is missing.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- App ---
    APP_ENV: str = "development"
    APP_NAME: str = "gdd-backend"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_CORS_ORIGINS: str = "http://localhost:5173"

    # --- DB ---
    DATABASE_URL: str

    # --- Redis ---
    REDIS_URL: str = "redis://localhost:6379/0"

    # --- Security ---
    SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    PASSWORD_MIN_LENGTH: int = 10
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # --- Rate limiting (Redis + slowapi; memory storage en dev) ---
    RATE_LIMIT_STORAGE_URI: str = "memory://"
    LOGIN_RATE_LIMIT: str = "60/minute"
    REFRESH_RATE_LIMIT: str = "120/minute"

    # --- Storage documental ---
    # localfs (dev/on-premise con disco cifrado) | s3 (AWS S3, MinIO, Ceph)
    STORAGE_DRIVER: str = "localfs"
    STORAGE_LOCAL_ROOT: str = "/var/gdd/storage"
    MAX_UPLOAD_MB: int = 25
    # stream: la API entrega el archivo (siempre auditado) | presigned: URL S3 de vida corta
    STORAGE_DOWNLOAD_MODE: str = "stream"

    # --- S3 ---
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ENDPOINT_URL: str = ""  # solo MinIO/Ceph; vacío en AWS
    S3_ACCESS_KEY_ID: str = ""  # vacío en AWS: se usa el rol IAM de la tarea
    S3_SECRET_ACCESS_KEY: str = ""
    S3_FORCE_PATH_STYLE: bool = False
    S3_SSE: str = "aws:kms"  # aws:kms | AES256 | "" (MinIO sin KMS)
    S3_KMS_KEY_ID: str = ""
    S3_SEND_CHECKSUM: bool = True
    S3_PRESIGNED_TTL_SECONDS: int = 60

    # --- Antivirus (ClamAV clamd) ---
    CLAMAV_HOST: str = ""
    CLAMAV_PORT: int = 3310
    ANTIVIRUS_REQUIRED: bool = False

    # --- OCR (Tesseract local; los documentos no salen del perímetro) ---
    OCR_ENABLED: bool = True
    OCR_LANG: str = "spa"
    OCR_MAX_PAGES: int = 2
    OCR_TIMEOUT_SECONDS: int = 40
    TESSERACT_CMD: str = ""

    # --- Asistente IA (Gemini) ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 30

    # --- Seed inicial ---
    SEED_TENANT_SLUG: str = "demo"
    SEED_TENANT_NAME: str = "Tenant Demo"
    SEED_ADMIN_EMAIL: str = "admin@demo.bitconsulting.com"
    SEED_ADMIN_PASSWORD: str = "ChangeMe123!"

    @field_validator("SECRET_KEY")
    @classmethod
    def _no_default_secret_in_prod(cls, v: str, info) -> str:  # type: ignore[no-untyped-def]
        env = (info.data or {}).get("APP_ENV", "development")
        if env == "production" and "CHANGE_ME" in v:
            raise ValueError("SECRET_KEY must be a real value in production")
        return v

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.APP_CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
