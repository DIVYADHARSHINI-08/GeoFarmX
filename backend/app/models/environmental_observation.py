"""
GeoFarmX environmental observation model.

Stores normalized agricultural and environmental
observations with quality metadata and provenance.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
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


class EnvironmentalObservation(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Represents a traceable environmental data value."""

    __tablename__ = "environmental_observations"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "field_boundary_id",
        ),

        ForeignKeyConstraint(
            [
                "source_variable_id",
                "source_id",
            ],
            [
                "source_variables.id",
                "source_variables.source_id",
            ],
            ondelete="RESTRICT",
        ),

        ForeignKeyConstraint(
            [
                "acquisition_id",
                "source_id",
                "field_boundary_id",
            ],
            [
                "data_acquisitions.id",
                "data_acquisitions.source_id",
                "data_acquisitions.field_boundary_id",
            ],
            ondelete="RESTRICT",
        ),

        CheckConstraint(
            "data_kind IN "
            "('numeric', 'categorical', 'text')",
            name="valid_data_kind",
        ),

        CheckConstraint(
            "value_status IN "
            "('present', 'missing', "
            "'invalid', 'not_applicable')",
            name="valid_value_status",
        ),

        CheckConstraint(
            "(value_status = 'present' AND "
            "((data_kind = 'numeric' "
            "AND numeric_value IS NOT NULL "
            "AND text_value IS NULL) "
            "OR (data_kind IN ('categorical', 'text') "
            "AND text_value IS NOT NULL "
            "AND numeric_value IS NULL))) "
            "OR (value_status <> 'present' "
            "AND numeric_value IS NULL "
            "AND text_value IS NULL "
            "AND missing_reason IS NOT NULL "
            "AND length(trim(missing_reason)) > 0)",
            name="consistent_observation_value",
        ),

        CheckConstraint(
            "evidence_type IN ("
            "'field_measurement', "
            "'satellite_estimate', "
            "'gridded_model', "
            "'reanalysis', "
            "'administrative_record', "
            "'user_reported', "
            "'derived_indicator', "
            "'model_prediction', "
            "'reference_knowledge')",
            name="valid_evidence_type",
        ),

        CheckConstraint(
            "temporal_kind IN "
            "('observation', 'forecast', 'static')",
            name="valid_temporal_kind",
        ),

        CheckConstraint(
            "(temporal_kind = 'static' "
            "AND valid_from IS NULL "
            "AND valid_to IS NULL) "
            "OR (valid_from IS NOT NULL "
            "AND valid_to IS NOT NULL "
            "AND valid_to >= valid_from)",
            name="valid_temporal_range",
        ),

        CheckConstraint(
    "temporal_kind <> 'forecast' "
    "OR issued_at IS NOT NULL "
    "OR COALESCE("
    "processing_metadata ->> 'forecast_issue_time_status', "
    "''"
    ") = 'not_provided'",
    name="forecast_requires_issue_time",
),

        CheckConstraint(
            "quality_status IN "
            "('unknown', 'good', 'warning', 'poor')",
            name="valid_quality_status",
        ),

        CheckConstraint(
            "spatial_resolution_m IS NULL "
            "OR spatial_resolution_m > 0",
            name="positive_spatial_resolution",
        ),

        CheckConstraint(
            "valid_pixel_fraction IS NULL "
            "OR valid_pixel_fraction BETWEEN 0 AND 1",
            name="valid_pixel_fraction_range",
        ),

        CheckConstraint(
            "spatial_support IN ("
            "'field_aggregate', 'grid_cell', "
            "'point_sample', 'regional', 'unknown')",
            name="valid_spatial_support",
        ),

        Index(
            "ix_env_observations_boundary_time",
            "field_boundary_id",
            "valid_from",
        ),
    )

    field_boundary_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "field_boundaries.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    source_variable_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    acquisition_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    variable_code_snapshot: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    data_kind: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    numeric_value: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    text_value: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    native_unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    value_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="present",
        server_default=text("'present'"),
    )

    missing_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    evidence_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    temporal_kind: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    valid_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    valid_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    issued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    spatial_resolution_m: Mapped[
        float | None
    ] = mapped_column(
        Float,
        nullable=True,
    )

    native_spatial_resolution: Mapped[
        str | None
    ] = mapped_column(
        String(100),
        nullable=True,
    )

    source_crs: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    spatial_support: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    aggregation_method: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    quality_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    quality_flags: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=list,
    )

    valid_pixel_fraction: Mapped[
        float | None
    ] = mapped_column(
        Float,
        nullable=True,
    )

    uncertainty_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    processing_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    processing_metadata: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )