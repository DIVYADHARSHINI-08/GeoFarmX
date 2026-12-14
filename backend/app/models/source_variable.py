"""
GeoFarmX source variable model.

Describes individual agricultural or environmental
variables available from registered datasets.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    true,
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
    from app.models.data_source import DataSource


class SourceVariable(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents an available dataset variable."""

    __tablename__ = "source_variables"

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "code",
        ),

        UniqueConstraint(
        "id",
        "source_id",
        ),

        CheckConstraint(
            "length(trim(code)) > 0 "
            "AND code = lower(trim(code))",
            name="valid_code",
        ),

        CheckConstraint(
            "data_kind IN "
            "('numeric', 'categorical', 'text')",
            name="valid_data_kind",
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

    code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    display_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    provider_variable_name: Mapped[
        str | None
    ] = mapped_column(
        String(150),
        nullable=True,
    )

    native_unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    canonical_unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    data_kind: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    evidence_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    source: Mapped[DataSource] = relationship(
        back_populates="variables",
    )