"""
GeoFarmX Centralized Application Configuration.

Loads and validates configuration from environment
variables and the backend .env file.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Absolute path to the backend directory
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application-wide configuration settings."""

    # Application settings
    app_name: str = "GeoFarmX"

    app_version: str = "0.1.0"

    app_environment: Literal[
        "development",
        "testing",
        "production"
    ] = "development"

    # Permitted frontend origins
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # Environment file configuration
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def is_development(self) -> bool:
        """Check whether development mode is enabled."""
        return self.app_environment == "development"

    @property
    def is_production(self) -> bool:
        """Check whether production mode is enabled."""
        return self.app_environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()


settings = get_settings()