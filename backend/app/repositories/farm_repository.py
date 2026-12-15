"""
GeoFarmX farm repository.

Provides owner-scoped agricultural farm database operations.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Farm


class FarmRepository:
    """Repository responsible for farm persistence."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def create(
        self,
        *,
        owner_id: UUID,
        name: str,
        description: str | None,
    ) -> Farm:
        """Create a farm for an authenticated owner."""

        farm = Farm(
            owner_id=owner_id,
            name=name,
            description=description,
            is_active=True,
        )

        self.session.add(farm)

        self.session.flush()

        self.session.refresh(farm)

        return farm

    def get_owned(
        self,
        *,
        farm_id: UUID,
        owner_id: UUID,
        for_update: bool = False,
    ) -> Farm | None:
        """Retrieve an active farm owned by the user."""

        statement = select(Farm).where(
            Farm.id == farm_id,
            Farm.owner_id == owner_id,
            Farm.is_active.is_(True),
        )

        if for_update:

            statement = statement.with_for_update()

        return self.session.scalar(statement)

    def list_owned(
        self,
        *,
        owner_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Farm]:
        """Return a paginated list of active owned farms."""

        statement = (
            select(Farm)
            .where(
                Farm.owner_id == owner_id,
                Farm.is_active.is_(True),
            )
            .order_by(Farm.id)
            .limit(limit)
            .offset(offset)
        )

        return list(
            self.session.scalars(statement).all()
        )

    def save(self, farm: Farm) -> Farm:
        """Persist changes to an existing farm."""

        self.session.flush()

        self.session.refresh(farm)

        return farm

    def deactivate(self, farm: Farm) -> None:
        """Deactivate a farm without deleting its records."""

        farm.is_active = False

        self.session.flush()