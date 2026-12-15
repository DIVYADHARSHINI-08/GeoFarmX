"""
GeoFarmX role repository.

Provides database access operations for application roles.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role


class RoleRepository:
    """Repository responsible for role database queries."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, role_id: UUID) -> Role | None:
        """Retrieve a role using its unique identifier."""

        return self.session.get(Role, role_id)

    def get_by_code(self, code: str) -> Role | None:
        """Retrieve a role using its unique code."""

        statement = select(Role).where(
            Role.code == code
        )

        return self.session.scalar(statement)

    def list_all(self) -> list[Role]:
        """Retrieve all roles in alphabetical code order."""

        statement = select(Role).order_by(Role.code)

        return list(
            self.session.scalars(statement).all()
        )