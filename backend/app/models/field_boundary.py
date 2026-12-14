"""
GeoFarmX geospatial field boundary model.

Stores versioned agricultural field geometries
using PostgreSQL and PostGIS.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Float,
    ForeignKey,
    Index,
    Integer,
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
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.field import Field


class FieldBoundary(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """
    Represents a historical revision of an
    agricultural field boundary.
    """

    __tablename__ = "field_boundaries"

    __table_args__ = (
        UniqueConstraint(
            "field_id",
            "version",
        ),

        CheckConstraint(
            "version >= 1",
            name="positive_version",
        ),

        CheckConstraint(
            "ST_IsValid(geometry)",
            name="valid_geometry",
        ),

        CheckConstraint(
            "NOT ST_IsEmpty(geometry)",
            name="non_empty_geometry",
        ),

        CheckConstraint(
            "area_m2 > 0",
            name="positive_area",
        ),

        CheckConstraint(
            "source IN "
            "('drawn', 'uploaded', 'survey', 'imported')",
            name="valid_source",
        ),

        Index(
            "ix_field_boundaries_geometry",
            "geometry",
            postgresql_using="gist",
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

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    geometry: Mapped[WKBElement] = mapped_column(
        Geometry(
            geometry_type="MULTIPOLYGON",
            srid=4326,
            dimension=2,
            spatial_index=False,
        ),
        nullable=False,
    )

    area_m2: Mapped[float] = mapped_column(
        Float,
        Computed(
            "ST_Area(CAST(geometry AS geography))",
            persisted=True,
        ),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    field: Mapped[Field] = relationship(
        back_populates="boundaries",
    )