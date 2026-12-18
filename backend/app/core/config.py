"""Application configuration loaded from environment variables with fail-fast production guards."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for MealOnWheel backend.

    Enforces strict production invariants at startup, including blocking DEMO_MODE
    when APP_ENV is set to production.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    api_base_url: str = "http://localhost:8000"
    cors_allowed_origins: str = "http://localhost:5173"
    demo_mode: bool = False
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/mealonwheel"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_anon_key: str = Field(
        default="",
        validation_alias=AliasChoices("SUPABASE_ANON_KEY", "VITE_SUPABASE_ANON_KEY"),
    )
    supabase_jwt_secret_or_jwks_url: str = ""

    storage_provider: Literal["local", "supabase"] = "local"
    local_storage_dir: str = "./.local_storage"
    storage_signing_secret: str = "dev-only-signing-secret-change-in-prod"  # noqa: S105
    storage_bucket_ngo_docs: str = "ngo-verification"
    storage_bucket_evidence: str = "distribution-evidence"
    signed_url_ttl_seconds: int = Field(default=300, ge=60, le=3600)
    max_upload_mb: int = Field(default=10, ge=1, le=50)

    handover_pin_hmac_secret: str = "dev-only-hmac-secret-change-in-prod"  # noqa: S105

    llm_provider: Literal["gemini", "none"] = "gemini"
    llm_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = Field(default=8.0, ge=1.0, le=30.0)
    llm_max_retries: int = Field(default=1, ge=0, le=3)
    llm_daily_token_quota: int = Field(default=500000, ge=0)

    routing_provider: Literal["haversine", "google_routes", "osrm"] = "haversine"
    places_provider: Literal["none", "google_places"] = "none"
    google_maps_api_key: str = ""
    osrm_base_url: str = ""

    email_provider: Literal["console", "brevo"] = "console"
    email_api_key: str = ""
    email_from_address: str = ""
    email_from_name: str = "MealOnWheel"
    brevo_api_base_url: str = "https://api.brevo.com/v3"

    auth_otp_ttl_seconds: int = Field(default=600, ge=120, le=1800)
    auth_otp_resend_seconds: int = Field(default=60, ge=15, le=300)
    auth_otp_max_attempts: int = Field(default=5, ge=1, le=10)
    auth_otp_redirect_url: str = ""

    rate_limit_default_per_min: int = Field(default=120, ge=10)
    rate_limit_ai_per_min: int = Field(default=10, ge=1)

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def enforce_production_invariants(self) -> Settings:
        """Fail fast if unsafe development flags or default secrets are active in production."""
        if self.app_env == "production":
            if self.demo_mode:
                raise RuntimeError("DEMO_MODE=true is strictly forbidden when APP_ENV=production")
            if (
                "dev-only" in self.storage_signing_secret
                or "dev-only" in self.handover_pin_hmac_secret
            ):
                raise RuntimeError(
                    "Default dev-only signing/HMAC secrets cannot be used in production"
                )
            if self.cors_allowed_origins.strip() == "*":
                raise RuntimeError("Wildcard CORS origins are forbidden in production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
