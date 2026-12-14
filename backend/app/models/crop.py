"""
GeoFarmX crop master model.

Maintains a centralized agricultural crop catalog
for cultivation records and future analytical services.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    String,
    Text,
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
    from app.models.cultivation_record import CultivationRecord


class Crop(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an agricultural crop catalog entry."""

    __tablename__ = "crops"

    __table_args__ = (
        CheckConstraint(
            "length(trim(code)) > 0",
            name="code_not_empty",
        ),
        CheckConstraint(
            "code = lower(trim(code))",
            name="code_normalized",
        ),
        CheckConstraint(
            "length(trim(common_name)) > 0",
            name="common_name_not_empty",
        ),
    )

    code: Mapped[str] = mapped_column(
        String(60),
        unique=True,
        nullable=False,
    )

    common_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        index=True,
    )

    scientific_name: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    category: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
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

    cultivation_records: Mapped[
        list[CultivationRecord]
    ] = relationship(
        back_populates="crop",
        passive_deletes="all",
    )