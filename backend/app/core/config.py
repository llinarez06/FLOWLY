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
    # Directorio del frontend compilado (dist/) para despliegues todo-en-uno
    # (p. ej. Seenode). Vacío = autodetección en /app/static_frontend si existe.
    FRONTEND_DIST_DIR: str = ""

    # --- DB ---
    DATABASE_URL: str
    # Conexión con el rol dueño del esquema, solo para migraciones y seed. En
    # ejecución la API usa DATABASE_URL con un rol sin privilegios (sin
    # SUPERUSER ni BYPASSRLS) para que las políticas RLS sí se apliquen.
    MIGRATION_DATABASE_URL: str = ""
    APP_DB_USER: str = ""
    APP_DB_PASSWORD: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_TIMEOUT: int = 30

    # --- Redis ---
    REDIS_URL: str = "redis://localhost:6379/0"

    # --- Security ---
    SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    PASSWORD_MIN_LENGTH: int = 10
    PASSWORD_MAX_LENGTH: int = 128
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    # Tenant cuyos super_admin administran la plataforma (alta de otros tenants).
    # Vacío = SEED_TENANT_SLUG.
    PLATFORM_TENANT_SLUG: str = ""
    # Documentación interactiva (/docs, /redoc). Desactivada por defecto (fail-closed).
    API_DOCS_ENABLED: bool = False

    # --- Rate limiting (Redis + slowapi; memory storage en dev) ---
    RATE_LIMIT_STORAGE_URI: str = "memory://"
    LOGIN_RATE_LIMIT: str = "10/minute"
    REFRESH_RATE_LIMIT: str = "60/minute"
    PASSWORD_CHANGE_RATE_LIMIT: str = "10/minute"
    OCR_RATE_LIMIT: str = "10/minute"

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

    # --- Seed inicial (sin contraseña hardcodeada; definir explícitamente por entorno) ---
    SEED_TENANT_SLUG: str = "demo"
    SEED_TENANT_NAME: str = "Flowly Plataforma"
    SEED_ADMIN_EMAIL: str = "admin@flowly.app"
    SEED_ADMIN_PASSWORD: str = ""

    @field_validator("SECRET_KEY")
    @classmethod
    def _no_default_secret_in_prod(cls, v: str, info) -> str:  # type: ignore[no-untyped-def]
        env = str((info.data or {}).get("APP_ENV", "development")).strip().lower()
        if env in {"production", "prod"}:
            lower = v.lower()
            if "change_me" in lower or "not-for-production" in lower or len(set(v)) < 10:
                raise ValueError("SECRET_KEY debe ser una clave criptográfica fuerte en producción")
        return v

    @field_validator("JWT_ALGORITHM")
    @classmethod
    def _safe_jwt_algorithm(cls, v: str) -> str:
        # Solo HMAC con SHA-2: impide «none» o confusiones de algoritmo.
        if v not in {"HS256", "HS384", "HS512"}:
            raise ValueError("JWT_ALGORITHM debe ser HS256, HS384 o HS512")
        return v

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() in {"production", "prod"}

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.APP_CORS_ORIGINS.split(",") if o.strip()]
        # Con allow_credentials=True nunca se permite wildcard '*'.
        return [o for o in origins if o != "*"]

    @property
    def platform_tenant_slug(self) -> str:
        return (self.PLATFORM_TENANT_SLUG or self.SEED_TENANT_SLUG).strip()

    @property
    def docs_enabled(self) -> bool:
        return self.API_DOCS_ENABLED and not self.is_production


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
