"""
GeoFarmX authentication session repository.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuthSession


class AuthSessionRepository:
    """Database access for authentication sessions."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def create(
        self,
        *,
        session_id: UUID,
        user_id: UUID,
        token_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> AuthSession:
        """Create an authenticated user session."""

        auth_session = AuthSession(
            id=session_id,
            user_id=user_id,
            token_hash=token_hash,
            created_at=created_at,
            expires_at=expires_at,
        )

        self.session.add(auth_session)

        self.session.flush()

        return auth_session

    def get_by_id(
        self,
        session_id: UUID,
        *,
        for_update: bool = False,
    ) -> AuthSession | None:
        """Retrieve an authentication session."""

        statement = select(AuthSession).where(
            AuthSession.id == session_id
        )

        if for_update:

            statement = statement.with_for_update()

        return self.session.scalar(statement)

    def revoke(
        self,
        auth_session: AuthSession,
        revoked_at: datetime,
    ) -> None:
        """Mark a session as revoked."""

        auth_session.revoked_at = revoked_at

        self.session.flush()