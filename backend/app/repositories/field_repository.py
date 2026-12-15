"""
GeoFarmX agricultural field repository.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Farm, Field


class FieldRepository:
    """Database operations for agricultural fields."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def create(
        self,
        *,
        farm_id: UUID,
        name: str,
        description: str | None,
    ) -> Field:
        """Create a field within an authorized farm."""

        field = Field(
            farm_id=farm_id,
            name=name,
            description=description,
            is_active=True,
        )

        self.session.add(field)

        self.session.flush()

        self.session.refresh(field)

        return field

    def get_owned(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        for_update: bool = False,
    ) -> Field | None:
        """Retrieve an active field within an owned farm."""

        statement = (
            select(Field)
            .join(
                Farm,
                Field.farm_id == Farm.id,
            )
            .where(
                Field.id == field_id,
                Field.farm_id == farm_id,
                Field.is_active.is_(True),
                Farm.owner_id == owner_id,
                Farm.is_active.is_(True),
            )
        )

        if for_update:

            statement = statement.with_for_update(
                of=Field,
            )

        return self.session.scalar(statement)

    def list_owned(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Field]:
        """Retrieve active fields belonging to an owned farm."""

        statement = (
            select(Field)
            .join(
                Farm,
                Field.farm_id == Farm.id,
            )
            .where(
                Field.farm_id == farm_id,
                Field.is_active.is_(True),
                Farm.owner_id == owner_id,
                Farm.is_active.is_(True),
            )
            .order_by(Field.id)
            .limit(limit)
            .offset(offset)
        )

        return list(
            self.session.scalars(statement).all()
        )

    def save(self, field: Field) -> Field:
        """Persist updates to an existing field."""

        self.session.flush()

        self.session.refresh(field)

        return field

    def deactivate(self, field: Field) -> None:
        """Deactivate a field without deleting its history."""

        field.is_active = False

        self.session.flush()