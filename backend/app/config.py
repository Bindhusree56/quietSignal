"""Application configuration via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_PARENT = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_PARENT.parent if APP_PARENT.name == "backend" else APP_PARENT


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    quietsignal_db_path: str = "./backend/data/quietsignal.sqlite3"
    quietsignal_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    quietsignal_news_provider: str = "auto"
    quietsignal_finbert_mode: str = "lazy"
    quietsignal_finbert_model: str = "ProsusAI/finbert"
    quietsignal_llm_provider: str = "fallback"
    quietsignal_llm_model: str = ""
    quietsignal_llm_api_key: str = ""
    finnhub_api_key: str = ""
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    quietsignal_log_level: str = "INFO"

    @property
    def db_path(self) -> Path:
        """Resolve SQLite database path consistently across repo-root and backend-root deploys."""
        raw = Path(self.quietsignal_db_path)
        if raw.is_absolute():
            return raw
        if APP_PARENT.name != "backend" and raw.parts[:1] == ("backend",):
            raw = Path(*raw.parts[1:])
        return (REPO_ROOT / raw).resolve()

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.quietsignal_cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
