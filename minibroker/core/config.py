"""Application configuration and settings management."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from environment or defaults.

    Field names map to env vars in SCREAMING_CASE (e.g. database_url -> DATABASE_URL).
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Mini Broker"
    version: str = "0.1.0"
    database_url: str = "sqlite:///./minibroker.db"
    environment: str = "development"
    secret_key: str = "dev-secret-change-in-production"


@lru_cache()
def get_settings() -> Settings:
    """Load and cache application settings."""

    return Settings()
