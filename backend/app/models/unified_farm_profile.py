"""
GeoFarmX Unified Farm Profile model.

Stores versioned agricultural intelligence
snapshots associated with field boundaries.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)


class UnifiedFarmProfile(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Represents a versioned field intelligence profile."""

    __tablename__ = "unified_farm_profiles"

    __table_args__ = (
        UniqueConstraint(
            "field_boundary_id",
            "version",
        ),

        UniqueConstraint(
            "id",
            "field_boundary_id",
        ),

        CheckConstraint(
            "version >= 1",
            name="positive_version",
        ),

        CheckConstraint(
            "status IN "
            "('draft', 'partial', 'ready')",
            name="valid_status",
        ),

        CheckConstraint(
            "length(trim(schema_version)) > 0",
            name="schema_version_not_empty",
        ),
    )

    field_boundary_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "field_boundaries.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    schema_version: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="1.0",
        server_default=text("'1.0'"),
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
        index=True,
    )

    as_of: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    location_context: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    agricultural_context: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    environmental_summary: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    quality_summary: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    generation_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )