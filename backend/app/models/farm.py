"""
GeoFarmX farm model.

Represents an agricultural property managed by
a registered platform user.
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
    from app.models.user import User
    from app.models.field import Field


class Farm(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents a registered agricultural farm."""

    __tablename__ = "farms"

    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "name",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="name_not_empty",
        ),
    )

    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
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

    owner: Mapped[User] = relationship(
        back_populates="farms",
    )

    fields: Mapped[list[Field]] = relationship(
        back_populates="farm",
        passive_deletes="all",
    )