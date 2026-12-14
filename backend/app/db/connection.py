"""
Database connectivity verification for GeoFarmX.

Verifies:
- PostgreSQL connectivity
- Active database identity
- Connected application user
- PostgreSQL version
- PostGIS availability
"""

import json

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_engine


class DatabaseConnectionError(RuntimeError):
    """Raised when database verification fails."""

    pass


def check_database_connection() -> dict[str, str]:
    """
    Verify the PostgreSQL and PostGIS connection.

    Returns database metadata when the connection
    and required spatial extension are available.
    """

    try:
        with get_engine().connect() as connection:

            result = connection.execute(
                text(
                    """
                    SELECT
                        current_database() AS database_name,
                        current_user AS database_user,
                        current_setting('server_version')
                            AS postgresql_version,
                        PostGIS_Lib_Version()
                            AS postgis_version
                    """
                )
            ).mappings().one()

            return {
                "status": "connected",
                "database_name": result["database_name"],
                "database_user": result["database_user"],
                "postgresql_version": result[
                    "postgresql_version"
                ],
                "postgis_version": result[
                    "postgis_version"
                ],
            }

    except ValueError:
        raise DatabaseConnectionError(
            "Database configuration is missing or invalid."
        ) from None

    except SQLAlchemyError:
        raise DatabaseConnectionError(
            "PostgreSQL or PostGIS verification failed. "
            "Check the database service, credentials "
            "and extension configuration."
        ) from None


def main() -> int:
    """Run database verification from the terminal."""

    try:
        result = check_database_connection()

        print("GeoFarmX database verification successful.")
        print(json.dumps(result, indent=4))

        return 0

    except DatabaseConnectionError as error:
        print(f"Database verification failed: {error}")

        return 1


if __name__ == "__main__":
    raise SystemExit(main())