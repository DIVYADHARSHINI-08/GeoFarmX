"""
GeoFarmX default application role initialization.
"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.session import get_engine
from app.models import Role


def seed_roles() -> None:
    """Create the default farmer role if it is missing."""

    engine = get_engine()

    statement = (
        insert(Role)
        .values(
            code="farmer",
            name="Farmer",
            description=(
                "Default role for registered "
                "agricultural users."
            ),
        )
        .on_conflict_do_nothing(
            index_elements=[Role.code]
        )
    )

    with engine.begin() as connection:

        connection.execute(statement)

        role = connection.execute(
            select(
                Role.id,
                Role.code,
                Role.name,
            ).where(
                Role.code == "farmer"
            )
        ).one()

        print(f"Role available: {role.code}")
        print(f"Role name: {role.name}")


if __name__ == "__main__":

    seed_roles()