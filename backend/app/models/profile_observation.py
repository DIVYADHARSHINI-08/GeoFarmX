"""
GeoFarmX profile observation association model.

Associates a versioned Unified Farm Profile with
the environmental evidence used to generate it.
"""

from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)


class ProfileObservation(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Links a farm profile to a specific observation."""

    __tablename__ = "profile_observations"

    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "observation_id",
        ),

        ForeignKeyConstraint(
            [
                "profile_id",
                "field_boundary_id",
            ],
            [
                "unified_farm_profiles.id",
                "unified_farm_profiles.field_boundary_id",
            ],
            ondelete="RESTRICT",
        ),

        ForeignKeyConstraint(
            [
                "observation_id",
                "field_boundary_id",
            ],
            [
                "environmental_observations.id",
                "environmental_observations.field_boundary_id",
            ],
            ondelete="RESTRICT",
        ),

        CheckConstraint(
            "evidence_role IN "
            "('primary', 'supporting', 'historical')",
            name="valid_evidence_role",
        ),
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

    field_boundary_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    evidence_role: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="primary",
        server_default=text("'primary'"),
    )