"""
Database readiness API tests for GeoFarmX.
"""

import os

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db.health import check_database_health
from app.main import app
from app.schemas.database import DatabaseHealthResponse


def mock_database_engine(postgis_version="3.7.0"):

    engine = MagicMock()

    connection = (
        engine.connect.return_value
        .__enter__.return_value
    )

    connection.execute.return_value.scalar_one.side_effect = [
        1,
        postgis_version,
    ]

    return engine, connection


def test_healthy_database():

    engine, _ = mock_database_engine()

    with patch(
        "app.db.health.get_engine",
        return_value=engine,
    ):

        result = check_database_health()

    assert result.status == "healthy"
    assert result.database == "connected"
    assert result.postgis == "available"


def test_database_unavailable():

    engine = MagicMock()

    engine.connect.side_effect = SQLAlchemyError(
        "Simulated database failure"
    )

    with patch(
        "app.db.health.get_engine",
        return_value=engine,
    ):

        result = check_database_health()

    assert result.status == "unavailable"
    assert result.database == "unavailable"
    assert result.postgis == "unknown"


def test_postgis_unavailable():

    engine, connection = mock_database_engine()

    connection.execute.return_value.scalar_one.side_effect = [
        1,
        SQLAlchemyError("Simulated PostGIS failure"),
    ]

    with patch(
        "app.db.health.get_engine",
        return_value=engine,
    ):

        result = check_database_health()

    assert result.status == "unavailable"
    assert result.database == "connected"
    assert result.postgis == "unavailable"


def test_database_health_api_success():

    result = DatabaseHealthResponse(
        status="healthy",
        database="connected",
        postgis="available",
        checked_at=datetime.now(timezone.utc),
    )

    with patch(
        "app.api.v1.system.check_database_health",
        return_value=result,
    ):

        with TestClient(app) as client:

            response = client.get(
                "/api/v1/system/database"
            )

    assert response.status_code == 200

    assert response.json()["status"] == "healthy"

    assert response.headers["cache-control"] == "no-store"


def test_database_health_api_failure():

    result = DatabaseHealthResponse(
        status="unavailable",
        database="unavailable",
        postgis="unknown",
        checked_at=datetime.now(timezone.utc),
    )

    with patch(
        "app.api.v1.system.check_database_health",
        return_value=result,
    ):

        with TestClient(app) as client:

            response = client.get(
                "/api/v1/system/database"
            )

    assert response.status_code == 503

    assert response.json()["database"] == "unavailable"

    assert response.json()["postgis"] == "unknown"


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Live database test is opt-in.",
)
def test_live_database_health_api():

    with TestClient(app) as client:

        response = client.get(
            "/api/v1/system/database"
        )

    assert response.status_code == 200

    assert response.json()["status"] == "healthy"

    assert response.json()["database"] == "connected"

    assert response.json()["postgis"] == "available"