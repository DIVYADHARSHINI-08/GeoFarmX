"""
GeoFarmX data acquisition model.

Records dataset retrieval operations, execution
status, timestamps and evidence provenance.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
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
    from app.models.data_source import DataSource


class DataAcquisition(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an individual data retrieval operation."""

    __tablename__ = "data_acquisitions"

    __table_args__ = (
        UniqueConstraint(
        "id",
        "source_id",
        "field_boundary_id",
        ),

        CheckConstraint(
            "status IN ("
            "'queued', 'running', 'succeeded', "
            "'failed', 'no_data')",
            name="valid_status",
        ),

        CheckConstraint(
            "(status = 'queued' "
            "AND started_at IS NULL "
            "AND finished_at IS NULL) "
            "OR (status = 'running' "
            "AND started_at IS NOT NULL "
            "AND finished_at IS NULL) "
            "OR (status IN "
            "('succeeded', 'failed', 'no_data') "
            "AND started_at IS NOT NULL "
            "AND finished_at IS NOT NULL)",
            name="consistent_lifecycle",
        ),

        CheckConstraint(
            "started_at IS NULL "
            "OR started_at >= created_at",
            name="valid_start_time",
        ),

        CheckConstraint(
            "finished_at IS NULL "
            "OR finished_at >= started_at",
            name="valid_finish_time",
        ),

        CheckConstraint(
            "requested_end_at IS NULL "
            "OR requested_start_at IS NULL "
            "OR requested_end_at >= requested_start_at",
            name="valid_requested_time_range",
        ),

        CheckConstraint(
            "status <> 'succeeded' "
            "OR (asset_reference IS NOT NULL "
            "AND length(trim(asset_reference)) > 0)",
            name="success_requires_asset",
        ),

        CheckConstraint(
            "status <> 'failed' "
            "OR (error_code IS NOT NULL "
            "AND length(trim(error_code)) > 0)",
            name="failure_requires_error_code",
        ),

        CheckConstraint(
            "payload_sha256 IS NULL "
            "OR length(payload_sha256) = 64",
            name="valid_checksum_length",
        ),
    )

    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "data_sources.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    field_boundary_id: Mapped[
        UUID | None
    ] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "field_boundaries.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="queued",
        server_default=text("'queued'"),
        index=True,
    )

    requested_start_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    requested_end_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    request_parameters: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    source_code_snapshot: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    provider_snapshot: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    dataset_version_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(100),
        nullable=True,
    )

    license_identifier_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(150),
        nullable=True,
    )

    attribution_snapshot: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    asset_reference: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    payload_sha256: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    source: Mapped[DataSource] = relationship(
        back_populates="acquisitions",
    )