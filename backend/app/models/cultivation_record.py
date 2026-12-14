"""
GeoFarmX cultivation record model.

Tracks agricultural crop cultivation within
a field-specific growing season.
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
    Uuid,
    text,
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
    from app.models.crop import Crop
    from app.models.growing_season import GrowingSeason


class CultivationRecord(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an individual crop cultivation cycle."""

    __tablename__ = "cultivation_records"

    __table_args__ = (
        CheckConstraint(
            "status IN "
            "('planned', 'active', 'harvested', 'cancelled')",
            name="valid_status",
        ),

        CheckConstraint(
            "irrigation_method IN "
            "('rainfed', 'drip', 'sprinkler', "
            "'surface', 'mixed', 'other', 'unknown')",
            name="valid_irrigation_method",
        ),

        CheckConstraint(
            "expected_harvest_on IS NULL "
            "OR planted_on IS NULL "
            "OR expected_harvest_on >= planted_on",
            name="valid_expected_harvest_date",
        ),

        CheckConstraint(
            "harvested_on IS NULL "
            "OR (planted_on IS NOT NULL "
            "AND harvested_on >= planted_on)",
            name="valid_actual_harvest_date",
        ),

        CheckConstraint(
            "status <> 'active' OR planted_on IS NOT NULL",
            name="active_requires_planting",
        ),

        CheckConstraint(
            "status <> 'planned' OR planted_on IS NULL",
            name="planned_not_planted",
        ),

        CheckConstraint(
            "(status = 'harvested' "
            "AND harvested_on IS NOT NULL) "
            "OR (status <> 'harvested' "
            "AND harvested_on IS NULL)",
            name="consistent_harvest_status",
        ),

        CheckConstraint(
            "(growth_stage IS NULL "
            "AND growth_stage_observed_on IS NULL) "
            "OR (growth_stage IS NOT NULL "
            "AND growth_stage_observed_on IS NOT NULL)",
            name="complete_growth_stage_observation",
        ),
    )

    season_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "growing_seasons.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    crop_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "crops.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    variety: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="planned",
        server_default=text("'planned'"),
        index=True,
    )

    planned_planting_on: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    planted_on: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    expected_harvest_on: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    harvested_on: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    growth_stage: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    growth_stage_observed_on: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
    )

    irrigation_method: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    season: Mapped[GrowingSeason] = relationship(
        back_populates="cultivation_records",
    )

    crop: Mapped[Crop] = relationship(
        back_populates="cultivation_records",
    )