"""Typed application settings, loaded from environment variables and the root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# The .env file lives at the repository root so all services share one file.
REPO_ROOT = Path(__file__).resolve().parents[3]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CollectIQ"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: LogLevel = "INFO"

    # Kept secret so the password never appears in logs or reprs.
    database_url: SecretStr
    # Only used by the test suite and scripts/create_databases.py.
    test_database_url: SecretStr | None = None
    db_connect_timeout_seconds: float = Field(default=5.0, gt=0)

    # Comma-separated in the environment, e.g. "http://localhost:4200,http://127.0.0.1:4200".
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    runner_url: AnyHttpUrl = AnyHttpUrl("http://localhost:4000")
    runner_timeout_seconds: float = Field(default=2.0, gt=0)

    # LLM configuration. The app starts without a key; chat then explains that it is not set up.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = Field(default=60.0, gt=0)
    # Retries with backoff on rate limits and server errors, before trying the fallback model.
    gemini_max_retries: int = Field(default=2, ge=0)

    # Local Sentence Transformers model for embeddings. Its vectors must have 384 dimensions,
    # the size of the knowledge_documents.embedding column.
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    # How many earlier messages of a conversation are sent with a new question.
    chat_history_messages: int = Field(default=10, ge=0)

    max_upload_size_mb: int = Field(default=50, gt=0)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def blank_api_key_means_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
