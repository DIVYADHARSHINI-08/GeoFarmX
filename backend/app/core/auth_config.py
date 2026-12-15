"""
GeoFarmX authentication configuration.

Loads authentication settings from environment variables
without exposing secret key values.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


BACKEND_DIR = Path(__file__).resolve().parents[2]


class AuthSettings(BaseSettings):
    """Authentication and token security settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        env_prefix="AUTH_",
        extra="ignore",
    )

    secret_key: SecretStr

    access_token_minutes: int = Field(
        default=30,
        ge=5,
        le=60,
    )

    issuer: str = Field(
        default="GeoFarmX",
        min_length=1,
    )

    audience: str = Field(
        default="GeoFarmX-API",
        min_length=1,
    )

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(
        cls,
        value: SecretStr,
    ) -> SecretStr:
        """Validate the configured hexadecimal secret."""

        secret = value.get_secret_value()

        if len(secret) != 64:
            raise ValueError(
                "Authentication secret must contain "
                "64 hexadecimal characters."
            )

        try:
            decoded_secret = bytes.fromhex(secret)

        except ValueError:
            raise ValueError(
                "Authentication secret must be hexadecimal."
            ) from None

        if len(decoded_secret) != 32:
            raise ValueError(
                "Authentication secret must represent "
                "32 bytes."
            )

        return value


@lru_cache
def get_auth_settings() -> AuthSettings:
    """Return cached authentication settings."""

    return AuthSettings()