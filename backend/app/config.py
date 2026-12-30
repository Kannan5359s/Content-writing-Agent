"""Application configuration backed by environment variables.

Secrets are stored internally via SecretStr and never serialized to API responses
or written to structured logs.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Runtime settings read from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_ROOT / ".env"), str(PROJECT_ROOT / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Provider credentials (never exposed in API responses)
    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3-flash-preview", alias="GEMINI_MODEL")
    tavily_api_key: SecretStr | None = Field(default=None, alias="TAVILY_API_KEY")

    # Workflow & safety guardrails
    max_revisions: int = Field(default=2, ge=0, le=5, alias="MAX_REVISIONS")
    max_search_queries: int = Field(default=5, ge=1, le=8, alias="MAX_SEARCH_QUERIES")
    max_results_per_query: int = Field(default=5, ge=1, le=10, alias="MAX_RESULTS_PER_QUERY")
    approval_score_threshold: float = Field(
        default=7.5, ge=1.0, le=10.0, alias="APPROVAL_SCORE_THRESHOLD"
    )
    max_content_length: int = Field(default=24000, ge=1000, le=100000, alias="MAX_CONTENT_LENGTH")

    # Timeouts & retries
    llm_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0, alias="LLM_TIMEOUT_SECONDS")
    search_timeout_seconds: float = Field(default=20.0, ge=3.0, le=120.0, alias="SEARCH_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, alias="LLM_MAX_RETRIES")
    search_max_retries: int = Field(default=2, ge=0, le=5, alias="SEARCH_MAX_RETRIES")

    # Persistence
    database_url: str = Field(
        default="backend/data/contentflow.db", alias="DATABASE_URL"
    )
    checkpoint_db_path: str = Field(
        default="backend/data/langgraph_checkpoints.sqlite", alias="CHECKPOINT_DB_PATH"
    )

    # Server
    backend_host: str = Field(default="127.0.0.1", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @computed_field
    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def resolved_db_path(self) -> Path:
        raw = self.database_url
        if raw.startswith("sqlite:///"):
            raw = raw.removeprefix("sqlite:///")
        path = Path(raw)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def resolved_checkpoint_path(self) -> Path:
        path = Path(self.checkpoint_db_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def get_gemini_key(self) -> str | None:
        if self.gemini_api_key is None:
            return None
        val = self.gemini_api_key.get_secret_value().strip()
        return val or None

    def get_tavily_key(self) -> str | None:
        if self.tavily_api_key is None:
            return None
        val = self.tavily_api_key.get_secret_value().strip()
        return val or None

    def missing_credentials(self, require_search: bool = True) -> list[str]:
        missing: list[str] = []
        if not self.get_gemini_key():
            missing.append("GEMINI_API_KEY")
        if require_search and not self.get_tavily_key():
            missing.append("TAVILY_API_KEY")
        return missing

    def config_status(self) -> dict[str, object]:
        gemini_ok = bool(self.get_gemini_key())
        tavily_ok = bool(self.get_tavily_key())
        missing = self.missing_credentials(require_search=True)
        return {
            "gemini_configured": gemini_ok,
            "tavily_configured": tavily_ok,
            "gemini_model": self.gemini_model,
            "ready": gemini_ok and tavily_ok,
            "missing_credentials": missing,
            "max_revisions": self.max_revisions,
            "max_search_queries": self.max_search_queries,
            "approval_score_threshold": self.approval_score_threshold,
            "max_content_length": self.max_content_length,
            "message": (
                "All required integrations are configured."
                if not missing
                else (
                    "Missing required environment variable(s): "
                    + ", ".join(missing)
                    + ". Copy .env.example to backend/.env and configure real API credentials."
                )
            ),
        }


def get_settings() -> Settings:
    """Create a fresh Settings snapshot reading current environment and .env files."""
    return Settings()
