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

from pydantic import Field, SecretStr
from sqlalchemy.engine import URL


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

        # PostgreSQL database configuration
    database_host: str = Field(
        default="localhost",
        min_length=1,
    )

    database_port: int = Field(
        default=5432,
        ge=1,
        le=65535,
    )

    database_name: str = Field(
        default="geofarmx",
        min_length=1,
    )

    database_user: str = Field(
        default="geofarmx_app",
        min_length=1,
    )

    database_password: SecretStr | None = None

    @property
    def database_url(self) -> URL:
        """
        Construct the SQLAlchemy PostgreSQL connection URL.

        Credentials are retrieved from environment settings.
        The password is not exposed through the default
        string representation of the URL.
        """

        if self.database_password is None:
            raise ValueError(
                "DATABASE_PASSWORD is not configured."
            )

        password = self.database_password.get_secret_value()

        if not password.strip():
            raise ValueError(
                "DATABASE_PASSWORD must not be empty."
            )

        if password == "YOUR_APPLICATION_DATABASE_PASSWORD":
            raise ValueError(
                "Replace the database password placeholder."
            )

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.database_user,
            password=password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()


settings = get_settings()

