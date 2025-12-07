"""Application configuration and settings management."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Settings loaded from environment or defaults."""

    app_name: str = "Mini Broker"
    version: str = "0.1.0"
    database_url: str = Field(default="sqlite:///./minibroker.db", env="DATABASE_URL")
    environment: str = Field(default="development", env="ENVIRONMENT")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """Load and cache application settings."""

    return Settings()
