"""
GeoFarmX application role initialization.
"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.session import get_engine
from app.models import Role


DEFAULT_ROLES = [
    {
        "code": "farmer",
        "name": "Farmer",
        "description": (
            "Default role for agricultural users "
            "and farm management."
        ),
    },
    {
        "code": "admin",
        "name": "Administrator",
        "description": (
            "Privileged role for authorized "
            "platform administration."
        ),
    },
]


def seed_roles() -> None:
    """Initialize the application roles safely."""

    engine = get_engine()

    statement = (
        insert(Role)
        .values(DEFAULT_ROLES)
        .on_conflict_do_nothing(
            index_elements=[Role.code]
        )
    )

    with engine.begin() as connection:

        connection.execute(statement)

        roles = connection.execute(
            select(
                Role.code,
                Role.name,
            )
            .where(
                Role.code.in_(
                    ["farmer", "admin"]
                )
            )
            .order_by(Role.code)
        ).all()

        print("GeoFarmX application roles:")

        for role in roles:

            print(f"- {role.code}: {role.name}")


if __name__ == "__main__":

    seed_roles()