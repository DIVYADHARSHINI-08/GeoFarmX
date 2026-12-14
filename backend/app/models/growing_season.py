"""
GeoFarmX growing season model.

Represents a configurable agricultural growing
period associated with an individual field.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.db.base import Base
from app.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.field import Field
    from app.models.cultivation_record import CultivationRecord


class GrowingSeason(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents a field-specific growing period."""

    __tablename__ = "growing_seasons"

    __table_args__ = (
        UniqueConstraint(
            "field_id",
            "name",
            "start_date",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="name_not_empty",
        ),
        CheckConstraint(
            "end_date >= start_date",
            name="valid_date_range",
        ),
    )

    field_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "fields.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    end_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    field: Mapped[Field] = relationship(
        back_populates="growing_seasons",
    )

    cultivation_records: Mapped[
        list[CultivationRecord]
    ] = relationship(
        back_populates="season",
        passive_deletes="all",
    )