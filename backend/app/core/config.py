"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "OpenSource Pulse"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
    )

    # Security & Authentication
    pulse_api_key: str | None = None
    pulse_admin_key: str | None = None
    pulse_tenant_keys: dict[str, str] = Field(default_factory=dict)
    webhook_signing_secret: str = "dev-webhook-secret-change-in-production"
    ssrf_protection_enabled: bool = True

    # Database
    database_url: str = "sqlite+aiosqlite:///./opensource_pulse.db"

    # Ingestion & Concurrency
    sync_concurrency_limit: int = Field(default=5, ge=1, le=50)
    source_timeout_seconds: float = Field(default=6.0, gt=0.5, le=30.0)
    max_response_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    enable_scheduler: bool = True
    scheduler_default_interval_seconds: int = Field(default=300, ge=30)

    # GitHub
    github_token: str | None = None

    # AI Provider
    ai_provider: Literal["ollama", "openai_compatible", "deterministic"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:latest"
    ai_timeout_seconds: float = Field(default=20.0, gt=1.0, le=120.0)
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_prompt_version: str = "v1"

    # Optional OpenAI-compatible provider (disabled by default)
    openai_compat_base_url: str | None = None
    openai_compat_api_key: str | None = None
    openai_compat_model: str | None = None

    @property
    def effective_admin_key(self) -> str | None:
        return self.pulse_admin_key or self.pulse_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
