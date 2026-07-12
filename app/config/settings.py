"""
Application configuration using Pydantic Settings.

Architecture Decision:
- Pydantic Settings provides validation, type safety, and .env file support
- Environment-specific configs inherit from base Settings
- No secrets in code; all loaded from environment variables
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="Enterprise Knowledge Chatbot", alias="APP_NAME")
    app_version: str = Field(default="2.0.0", alias="APP_VERSION")
    environment: Literal["development", "staging", "production"] = Field(
        default="development", alias="ENVIRONMENT"
    )
    debug: bool = Field(default=False, alias="DEBUG")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    # Database
    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/enterprise_chatbot.db",
        alias="DATABASE_URL",
    )

    # Google OAuth
    google_client_id: str | None = Field(default=None, alias="GOOGLE_CLIENT_ID")
    google_client_secret: str | None = Field(default=None, alias="GOOGLE_CLIENT_SECRET")
    google_redirect_uri: str = Field(
        default="http://localhost:8000/auth/callback", alias="GOOGLE_REDIRECT_URI"
    )

    # Google Service Account
    google_service_account_file: Path | None = Field(
        default=None, alias="GOOGLE_SERVICE_ACCOUNT_FILE"
    )

    # Google Drive
    drive_folder_id: str | None = Field(default=None, alias="DRIVE_FOLDER_ID")
    sync_interval_minutes: int = Field(default=60, alias="SYNC_INTERVAL_MINUTES")

    # Embedding
    embedding_provider: str = Field(
        default="sentence_transformers", alias="EMBEDDING_PROVIDER"
    )
    embedding_model: str | None = Field(default=None, alias="EMBEDDING_MODEL")

    # LLM
    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    llm_model: str | None = Field(default=None, alias="LLM_MODEL")
    llm_timeout: float = Field(default=60.0, alias="LLM_TIMEOUT")

    # API Keys
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    ollama_base_url: str | None = Field(default=None, alias="OLLAMA_BASE_URL")

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )
    log_format: Literal["json", "text"] = Field(default="json", alias="LOG_FORMAT")

    # Security
    secret_key: str = Field(default="change_this_in_production", alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(default=30, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Ensure database URL uses async driver if SQLite."""
        if v.startswith("sqlite://") and "aiosqlite" not in v:
            v = v.replace("sqlite://", "sqlite+aiosqlite://")
        return v

    @field_validator("google_service_account_file")
    @classmethod
    def validate_service_account_path(cls, v: Path | None) -> Path | None:
        """Validate service account file exists if provided."""
        if v is not None and not v.exists():
            raise ValueError(f"Service account file not found: {v}")
        return v

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == "production"

    @property
    def database_path(self) -> Path:
        """Extract database file path from URL."""
        if "aiosqlite" in self.database_url:
            return Path(self.database_url.replace("sqlite+aiosqlite:///", ""))
        return Path(self.database_url.replace("sqlite:///", ""))


@lru_cache
def get_settings() -> Settings:
    """
    Cached settings instance.

    Using lru_cache ensures settings are loaded once per process,
    reducing I/O and maintaining consistency.
    """
    return Settings()
