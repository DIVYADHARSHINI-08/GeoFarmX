"""
GeoFarmX database configuration tests.

Tests database environment settings, credential masking,
connection URL construction and configuration validation.

No live PostgreSQL connection is required.
"""

import pytest

from pydantic import ValidationError

from app.core.config import Settings


def create_test_settings(**overrides) -> Settings:
    """Create isolated settings using synthetic credentials."""

    values = {
        "database_host": "localhost",
        "database_port": 5432,
        "database_name": "geofarmx",
        "database_user": "geofarmx_app",
        "database_password": "synthetic-test-password",
    }

    values.update(overrides)

    return Settings(
        _env_file=None,
        **values,
    )


def test_database_settings() -> None:
    """Verify the configured database settings."""

    settings = create_test_settings()

    assert settings.database_host == "localhost"
    assert settings.database_port == 5432
    assert settings.database_name == "geofarmx"
    assert settings.database_user == "geofarmx_app"


def test_database_url_creation() -> None:
    """Verify PostgreSQL connection URL construction."""

    settings = create_test_settings()

    url = settings.database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "geofarmx_app"
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "geofarmx"


def test_database_password_masking() -> None:
    """Verify that credentials are masked by default."""

    password = "synthetic-test-password"

    settings = create_test_settings(
        database_password=password,
    )

    assert password not in str(settings.database_password)
    assert password not in str(settings.database_url)
    assert password not in repr(settings)
    assert "***" in str(settings.database_url)


def test_special_characters_in_password() -> None:
    """Verify preservation of URL special characters."""

    password = "Test@Pass#2026/%!"

    settings = create_test_settings(
        database_password=password,
    )

    assert settings.database_url.password == password


@pytest.mark.parametrize(
    "invalid_password",
    [
        None,
        "",
        "   ",
        "YOUR_APPLICATION_DATABASE_PASSWORD",
    ],
)
def test_invalid_database_password(
    invalid_password,
) -> None:
    """Reject missing, empty or placeholder credentials."""

    settings = create_test_settings(
        database_password=invalid_password,
    )

    with pytest.raises(ValueError):
        _ = settings.database_url


@pytest.mark.parametrize(
    "invalid_port",
    [
        0,
        -1,
        65536,
        "invalid",
    ],
)
def test_invalid_database_port(invalid_port) -> None:
    """Reject invalid PostgreSQL port configurations."""

    with pytest.raises(ValidationError):
        create_test_settings(
            database_port=invalid_port,
        )