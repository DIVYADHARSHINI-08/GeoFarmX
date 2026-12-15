"""
GeoFarmX role service.

Provides role-related application logic independently
of HTTP routes and database implementation details.
"""

from app.models import Role

from app.repositories.role_repository import (
    RoleRepository,
)


class RoleNotFoundError(LookupError):
    """Raised when a required application role is missing."""


class RoleService:
    """Application service for role management."""

    def __init__(
        self,
        repository: RoleRepository,
    ) -> None:

        self.repository = repository

    @staticmethod
    def normalize_code(code: str) -> str:
        """Normalize a role code for consistent lookup."""

        normalized_code = code.strip().lower()

        if not normalized_code:
            raise ValueError(
                "Role code cannot be empty."
            )

        return normalized_code

    def find_by_code(self, code: str) -> Role | None:
        """Find a role using a normalized code."""

        normalized_code = self.normalize_code(code)

        return self.repository.get_by_code(
            normalized_code
        )

    def require_role(self, code: str) -> Role:
        """Retrieve a role or raise an application error."""

        normalized_code = self.normalize_code(code)

        role = self.repository.get_by_code(
            normalized_code
        )

        if role is None:
            raise RoleNotFoundError(
                f"Role '{normalized_code}' was not found."
            )

        return role

    def list_roles(self) -> list[Role]:
        """Retrieve all available application roles."""

        return self.repository.list_all()