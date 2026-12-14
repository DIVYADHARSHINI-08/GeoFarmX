"""
Live PostgreSQL and PostGIS health monitoring.
"""

from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.db.session import get_engine
from app.schemas.database import DatabaseHealthResponse


def check_database_health() -> DatabaseHealthResponse:
    """
    Check PostgreSQL connectivity and PostGIS availability.

    PostgreSQL and PostGIS are checked separately so
    that partial database failures can be identified.
    """

    database_status = "unavailable"
    postgis_status = "unknown"

    try:

        with get_engine().connect() as connection:

            result = connection.execute(
                text("SELECT 1")
            ).scalar_one()

            if result == 1:

                database_status = "connected"

                try:

                    postgis_version = connection.execute(
                        text("SELECT PostGIS_Lib_Version()")
                    ).scalar_one()

                    if postgis_version:
                        postgis_status = "available"
                    else:
                        postgis_status = "unavailable"

                except DBAPIError as error:

                    if error.connection_invalidated:

                        database_status = "unavailable"
                        postgis_status = "unknown"

                    else:

                        postgis_status = "unavailable"

                except SQLAlchemyError:

                    postgis_status = "unavailable"

    except (SQLAlchemyError, ValueError):

        database_status = "unavailable"
        postgis_status = "unknown"

    overall_status = (
        "healthy"
        if database_status == "connected"
        and postgis_status == "available"
        else "unavailable"
    )

    return DatabaseHealthResponse(
        status=overall_status,
        database=database_status,
        postgis=postgis_status,
        checked_at=datetime.now(timezone.utc),
    )