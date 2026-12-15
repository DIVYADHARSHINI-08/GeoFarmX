"""
GeoFarmX agricultural alert model.

Stores analytical warnings, severity,
acknowledgement and resolution information.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Alert(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an agricultural intelligence alert."""

    __tablename__ = "alerts"

    __table_args__ = (
        CheckConstraint(
            "severity IN ("
            "'info', 'warning', 'high', 'critical')",
            name="valid_severity",
        ),

        CheckConstraint(
            "status IN ("
            "'open', 'acknowledged', 'resolved')",
            name="valid_status",
        ),

        CheckConstraint(
            "(status = 'open' "
            "AND acknowledged_at IS NULL "
            "AND resolved_at IS NULL) "
            "OR (status = 'acknowledged' "
            "AND acknowledged_at IS NOT NULL "
            "AND resolved_at IS NULL) "
            "OR (status = 'resolved' "
            "AND resolved_at IS NOT NULL)",
            name="consistent_lifecycle",
        ),

        CheckConstraint(
            "resolved_at IS NULL "
            "OR acknowledged_at IS NULL "
            "OR resolved_at >= acknowledged_at",
            name="valid_resolution_time",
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

    alert_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="info",
        server_default=text("'info'"),
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="open",
        server_default=text("'open'"),
        index=True,
    )

    recommended_action: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    limitations: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    acknowledged_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    valid_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )