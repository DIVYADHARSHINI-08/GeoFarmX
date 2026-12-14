"""
GeoFarmX agricultural field model.

Represents an individual agricultural management
unit within a registered farm.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    true,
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
    from app.models.farm import Farm
    from app.models.field_boundary import FieldBoundary
    from app.models.growing_season import GrowingSeason

class Field(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an agricultural field."""

    __tablename__ = "fields"

    __table_args__ = (
        UniqueConstraint(
            "farm_id",
            "name",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="name_not_empty",
        ),
    )

    farm_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "farms.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    farm: Mapped[Farm] = relationship(
        back_populates="fields",
    )

    boundaries: Mapped[list[FieldBoundary]] = relationship(
        back_populates="field",
        order_by="FieldBoundary.version",
        passive_deletes="all",
    )

    growing_seasons: Mapped[
        list[GrowingSeason]
    ] = relationship(
        back_populates="field",
        passive_deletes="all",
        order_by="GrowingSeason.start_date",
    )

    