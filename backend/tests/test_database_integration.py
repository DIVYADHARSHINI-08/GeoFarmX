"""
FastAPI database integration tests for GeoFarmX.

Verifies:
- Database dependency injection
- Independent request sessions
- Session cleanup
- Transaction rollback
- Application lifespan cleanup
- Optional live database API connectivity
"""

import os

from unittest.mock import MagicMock, patch

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.dependencies import DatabaseSession
from app.main import app


# Isolated test application.
# These endpoints are not exposed by GeoFarmX itself.
test_app = FastAPI()


@test_app.get("/session-test")
def session_test(db: DatabaseSession):

    result = db.execute(
        text("SELECT 1")
    ).scalar_one()

    return {
        "database_result": result,
    }


@test_app.get("/rollback-test")
def rollback_test(db: DatabaseSession):

    raise HTTPException(
        status_code=409,
        detail="Intentional transaction failure.",
    )


def test_request_database_sessions() -> None:
    """Verify independent sessions for different requests."""

    first_session = MagicMock()
    second_session = MagicMock()

    first_session.execute.return_value.scalar_one.return_value = 1

    second_session.execute.return_value.scalar_one.return_value = 1

    session_factory = MagicMock()

    session_factory.side_effect = [
        first_session,
        second_session,
    ]

    with patch(
        "app.db.session.get_session_factory",
        return_value=session_factory,
    ):

        with TestClient(test_app) as client:

            first_response = client.get("/session-test")

            second_response = client.get("/session-test")

    assert first_response.status_code == 200

    assert second_response.status_code == 200

    assert first_response.json() == {
        "database_result": 1,
    }

    assert second_response.json() == {
        "database_result": 1,
    }

    assert session_factory.call_count == 2

    first_session.close.assert_called_once()
    second_session.close.assert_called_once()


def test_failed_request_rolls_back() -> None:
    """Verify rollback and cleanup when an endpoint fails."""

    mock_session = MagicMock()

    session_factory = MagicMock(
        return_value=mock_session,
    )

    with patch(
        "app.db.session.get_session_factory",
        return_value=session_factory,
    ):

        with TestClient(test_app) as client:

            response = client.get("/rollback-test")

    assert response.status_code == 409

    mock_session.rollback.assert_called_once()

    mock_session.close.assert_called_once()


def test_application_shutdown_cleanup() -> None:
    """Verify database cleanup during application shutdown."""

    with patch(
        "app.core.lifespan.dispose_database",
    ) as cleanup:

        with TestClient(app) as client:

            response = client.get(
                "/api/v1/system/health"
            )

            assert response.status_code == 200

            cleanup.assert_not_called()

        cleanup.assert_called_once()


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Live database integration tests are opt-in.",
)
def test_live_fastapi_database_request() -> None:
    """Verify a FastAPI request using the real database."""

    with TestClient(test_app) as client:

        response = client.get("/session-test")

    assert response.status_code == 200

    assert response.json() == {
        "database_result": 1,
    }