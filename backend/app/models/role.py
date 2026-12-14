"""
GeoFarmX role model.

Defines platform-level user roles for future
role-based access control.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.user import User


class Role(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents a platform user role."""

    __tablename__ = "roles"

    __table_args__ = (
        CheckConstraint(
            "length(trim(code)) > 0",
            name="code_not_empty",
        ),
        CheckConstraint(
            "code = lower(trim(code))",
            name="code_normalized",
        ),
    )

    code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    users: Mapped[list[User]] = relationship(
        back_populates="role",
        passive_deletes="all",
    )