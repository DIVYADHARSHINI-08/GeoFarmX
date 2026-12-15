"""
GeoFarmX decision result model.

Stores analytical findings, explainable outputs,
scores, confidence information and limitations.
"""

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


class DecisionResult(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Represents an explainable analytical result."""

    __tablename__ = "decision_results"

    __table_args__ = (
        UniqueConstraint(
            "analysis_run_id",
            "result_code",
        ),

        UniqueConstraint(
            "id",
            "profile_id",
        ),

        ForeignKeyConstraint(
            [
                "analysis_run_id",
                "profile_id",
            ],
            [
                "analysis_runs.id",
                "analysis_runs.profile_id",
            ],
            ondelete="RESTRICT",
        ),

        CheckConstraint(
            "category IN ("
            "'crop_suitability', 'crop_health', "
            "'water', 'climate', 'risk')",
            name="valid_category",
        ),

        CheckConstraint(
            "status IN "
            "('available', 'insufficient_data')",
            name="valid_status",
        ),

        CheckConstraint(
            "(score IS NULL AND score_label IS NULL) "
            "OR (score IS NOT NULL "
            "AND score BETWEEN 0 AND 1 "
            "AND score_label IS NOT NULL "
            "AND length(trim(score_label)) > 0)",
            name="valid_score",
        ),

        CheckConstraint(
            "rank IS NULL OR rank >= 1",
            name="positive_rank",
        ),

        CheckConstraint(
            "status <> 'insufficient_data' "
            "OR (score IS NULL AND rank IS NULL)",
            name="insufficient_data_has_no_score",
        ),

        CheckConstraint(
            "category <> 'crop_suitability' "
            "OR status <> 'available' "
            "OR crop_id IS NOT NULL",
            name="crop_result_requires_crop",
        ),

        CheckConstraint(
            "confidence_level IN "
            "('unknown', 'low', 'medium', 'high')",
            name="valid_confidence_level",
        ),

        CheckConstraint(
            "confidence_level = 'unknown' "
            "OR (confidence_basis IS NOT NULL "
            "AND length(trim(confidence_basis)) > 0)",
            name="confidence_requires_basis",
        ),

        CheckConstraint(
            "valid_until IS NULL "
            "OR valid_until >= created_at",
            name="valid_expiration",
        ),
    )

    analysis_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    crop_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "crops.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    result_code: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="available",
        server_default=text("'available'"),
    )

    score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    score_label: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    rank: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    explanation: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    confidence_level: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    confidence_basis: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    limitations: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    valid_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    result_payload: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )

    explanation_details: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )