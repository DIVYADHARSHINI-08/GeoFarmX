"""
GeoFarmX analysis run model.

Records analytical service executions, method
versions, input metadata and execution status.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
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
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AnalysisRun(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents one analytical service execution."""

    __tablename__ = "analysis_runs"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "profile_id",
        ),

        CheckConstraint(
            "method_type IN ("
            "'rule_based', 'machine_learning', "
            "'statistical', 'hybrid')",
            name="valid_method_type",
        ),

        CheckConstraint(
            "status IN ("
            "'queued', 'running', 'succeeded', "
            "'failed', 'insufficient_data')",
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
            "('succeeded', 'failed', 'insufficient_data') "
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
            "status <> 'failed' "
            "OR (error_code IS NOT NULL "
            "AND length(trim(error_code)) > 0)",
            name="failure_requires_error_code",
        ),

        CheckConstraint(
            "length(trim(method_version)) > 0",
            name="method_version_not_empty",
        ),
    )

    profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "unified_farm_profiles.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    service_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    method_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    method_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    method_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model_artifact_reference: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="queued",
        server_default=text("'queued'"),
        index=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    input_parameters: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    feature_snapshot: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    execution_metadata: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    limitations: Mapped[str | None] = mapped_column(
        Text,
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