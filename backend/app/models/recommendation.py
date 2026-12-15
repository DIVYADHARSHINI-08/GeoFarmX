"""
GeoFarmX agricultural recommendation model.

Stores advisory recommendations, impact levels
and human review information.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Recommendation(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an agricultural advisory recommendation."""

    __tablename__ = "recommendations"

    __table_args__ = (
        CheckConstraint(
            "priority IN ('low', 'medium', 'high')",
            name="valid_priority",
        ),

        CheckConstraint(
            "impact_level IN ('low', 'medium', 'high')",
            name="valid_impact_level",
        ),

        CheckConstraint(
            "review_status IN ("
            "'pending', 'approved', "
            "'rejected', 'not_required')",
            name="valid_review_status",
        ),

        CheckConstraint(
            "impact_level <> 'high' OR requires_review",
            name="high_impact_requires_review",
        ),

        CheckConstraint(
            "(requires_review AND review_status IN "
            "('pending', 'approved', 'rejected')) "
            "OR (NOT requires_review "
            "AND review_status = 'not_required')",
            name="consistent_review_requirement",
        ),

        CheckConstraint(
            "(review_status IN ('approved', 'rejected') "
            "AND reviewed_by_id IS NOT NULL "
            "AND reviewed_at IS NOT NULL) "
            "OR (review_status IN "
            "('pending', 'not_required') "
            "AND reviewed_by_id IS NULL "
            "AND reviewed_at IS NULL)",
            name="consistent_review_record",
        ),

        CheckConstraint(
            "valid_until IS NULL "
            "OR valid_until >= created_at",
            name="valid_expiration",
        ),
    )

    decision_result_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "decision_results.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    rationale: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    priority: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="medium",
        server_default=text("'medium'"),
    )

    impact_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="medium",
        server_default=text("'medium'"),
    )

    requires_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    review_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )

    reviewed_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    review_notes: Mapped[str | None] = mapped_column(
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