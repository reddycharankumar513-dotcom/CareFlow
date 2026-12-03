from functools import lru_cache
from typing import List

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized environment-driven configuration for CareFlow backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CareFlow"
    APP_ENV: str = "development"
    VERCEL: bool = False
    VERCEL_ENV: str = ""
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "careflow-dev-secret-change-in-production-64chars-minimum-entropy"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    ALGORITHM: str = "HS256"

    # Supports postgresql+psycopg://... in production/Docker and sqlite:///... for quick local verification
    DATABASE_URL: str = "sqlite:///./careflow_dev.db"
    ENABLE_PG_RLS: bool = True

    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    REDIS_URL: str = "redis://localhost:6379/0"
    AUTH_MODE: str = "hybrid"  # hybrid | firebase | local_jwt
    FIREBASE_PROJECT_ID: str = ""

    ASSISTANT_TRANSCRIPT_KEY: str = ""

    AI_DEFAULT_PROVIDER: str = "deterministic_fallback"
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GROQ_API_KEY: str = ""

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    ABDM_ENABLED: bool = False
    FHIR_ADAPTER_ENABLED: bool = False
    DICOM_PACS_ENABLED: bool = False

    @property
    def hosted_vercel(self) -> bool:
        return self.VERCEL and self.VERCEL_ENV != "development"

    @model_validator(mode="after")
    def validate_hosted_services(self):
        if not self.hosted_vercel:
            return self
        if self.APP_ENV != "production":
            raise ValueError("Set APP_ENV=production for Vercel preview and production deployments")
        if not self.DATABASE_URL.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
            raise ValueError(
                "Vercel deployments require a persistent PostgreSQL DATABASE_URL; local SQLite is unsupported"
            )
        if len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith(("careflow-dev-", "replace-")):
            raise ValueError("Configure a private SECRET_KEY of at least 32 characters for Vercel")
        if not self.ASSISTANT_TRANSCRIPT_KEY:
            raise ValueError("Configure ASSISTANT_TRANSCRIPT_KEY for encrypted assistant records")
        return self

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v: object) -> List[str]:
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return v
        return ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
