"""
GeoFarmX decision evidence model.

Connects analytical results to environmental
observations included in the source farm profile.
"""

from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)


class DecisionEvidence(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Represents evidence supporting an analytical result."""

    __tablename__ = "decision_evidence"

    __table_args__ = (
        UniqueConstraint(
            "decision_result_id",
            "observation_id",
        ),

        ForeignKeyConstraint(
            [
                "decision_result_id",
                "profile_id",
            ],
            [
                "decision_results.id",
                "decision_results.profile_id",
            ],
            ondelete="RESTRICT",
        ),

        ForeignKeyConstraint(
            [
                "profile_id",
                "observation_id",
            ],
            [
                "profile_observations.profile_id",
                "profile_observations.observation_id",
            ],
            ondelete="RESTRICT",
        ),

        CheckConstraint(
            "evidence_role IN ("
            "'supporting', 'limiting', "
            "'contextual', 'missing')",
            name="valid_evidence_role",
        ),
    )

    decision_result_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    profile_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    observation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    evidence_role: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    explanation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )