"""
GeoFarmX user repository.

Provides database access operations for user accounts.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from sqlalchemy.orm import Session

from app.models import User


class UserRepository:
    """Repository for application users."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def get_by_id(
        self,
        user_id: UUID,
    ) -> User | None:

        return self.session.get(
            User,
            user_id,
        )

    def get_by_email(
        self,
        email: str,
    ) -> User | None:

        statement = select(User).where(
            User.email == email
        )

        return self.session.scalar(
            statement
        )

    def create_if_email_available(
        self,
        *,
        full_name: str,
        email: str,
        password_hash: str,
        role_id: UUID,
    ) -> User | None:
        """Create a user without allowing duplicate emails."""

        statement = (
            insert(User)
            .values(
                full_name=full_name,
                email=email,
                password_hash=password_hash,
                role_id=role_id,
                is_active=True,
            )
            .on_conflict_do_nothing(
                index_elements=[User.email]
            )
            .returning(User)
        )

        return self.session.scalars(
            statement
        ).one_or_none()