"""
Tests for GeoFarmX environment configuration.
"""

import pytest

from pydantic import ValidationError

from app.core.config import Settings


def test_application_configuration():
    """Verify that application configuration is accepted."""

    config = Settings(
        _env_file=None,
        app_name="GeoFarmX",
        app_version="0.1.0",
        app_environment="development",
    )

    assert config.app_name == "GeoFarmX"
    assert config.app_version == "0.1.0"
    assert config.is_development is True
    assert config.is_production is False


def test_production_environment():
    """Verify production environment detection."""

    config = Settings(
        _env_file=None,
        app_environment="production",
    )

    assert config.is_production is True
    assert config.is_development is False


def test_invalid_environment():
    """Reject unsupported environment values."""

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_environment="invalid",
        )


def test_environment_variable_override(monkeypatch):
    """Verify environment variable loading."""

    monkeypatch.setenv(
        "APP_NAME",
        "GeoFarmX Test"
    )

    config = Settings(_env_file=None)

    assert config.app_name == "GeoFarmX Test"


def test_environment_file_loading(tmp_path, monkeypatch):
    """Verify loading configuration from an environment file."""

    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("APP_VERSION", raising=False)

    env_file = tmp_path / ".env"

    env_file.write_text(
        "APP_NAME=GeoFarmX Testing\n"
        "APP_VERSION=0.2.0\n",
        encoding="utf-8",
    )

    config = Settings(_env_file=env_file)

    assert config.app_name == "GeoFarmX Testing"
    assert config.app_version == "0.2.0"


def test_cors_configuration():
    """Verify permitted frontend origins."""

    config = Settings(
        _env_file=None,
        cors_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
    )

    assert "http://localhost:5173" in config.cors_origins
    assert "http://127.0.0.1:5173" in config.cors_origins
    assert "https://untrusted.example" not in config.cors_origins