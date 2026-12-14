"""
GeoFarmX data source registry model.

Maintains metadata about agricultural,
environmental and geospatial datasets.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    false,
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
    from app.models.source_variable import SourceVariable
    from app.models.data_acquisition import DataAcquisition


class DataSource(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    """Represents a registered agricultural data source."""

    __tablename__ = "data_sources"

    __table_args__ = (
        CheckConstraint(
            "length(trim(code)) > 0 "
            "AND code = lower(trim(code))",
            name="valid_code",
        ),

        CheckConstraint(
            "category IN ("
            "'satellite', 'weather', 'climate', "
            "'soil', 'terrain', 'hydrology', "
            "'crop', 'administrative', "
            "'knowledge', 'field')",
            name="valid_category",
        ),

        CheckConstraint(
            "coverage_scope IN "
            "('global', 'country', 'regional')",
            name="valid_coverage_scope",
        ),

        CheckConstraint(
            "country_code IS NULL OR "
            "(length(country_code) = 2 "
            "AND country_code = upper(country_code))",
            name="valid_country_code",
        ),

        CheckConstraint(
            "(coverage_scope = 'global' "
            "AND country_code IS NULL "
            "AND region_name IS NULL) "
            "OR (coverage_scope = 'country' "
            "AND country_code IS NOT NULL "
            "AND region_name IS NULL) "
            "OR (coverage_scope = 'regional' "
            "AND country_code IS NOT NULL "
            "AND region_name IS NOT NULL "
            "AND length(trim(region_name)) > 0)",
            name="consistent_coverage",
        ),

        CheckConstraint(
            "spatial_resolution_m IS NULL "
            "OR spatial_resolution_m > 0",
            name="positive_spatial_resolution",
        ),

        CheckConstraint(
            "access_method IN ("
            "'api', 'stac', 'gee', 'download', "
            "'wms', 'wcs', 'webdav', 'manual')",
            name="valid_access_method",
        ),

        CheckConstraint(
            "access_status IN "
            "('unknown', 'available', 'unavailable')",
            name="valid_access_status",
        ),

        CheckConstraint(
            "license_status IN "
            "('unknown', 'permitted', "
            "'restricted', 'prohibited')",
            name="valid_license_status",
        ),

        CheckConstraint(
            "priority >= 0",
            name="non_negative_priority",
        ),

        CheckConstraint(
            "NOT is_enabled OR ("
            "access_status = 'available' "
            "AND license_status = 'permitted' "
            "AND license_identifier IS NOT NULL "
            "AND length(trim(license_identifier)) > 0 "
            "AND license_checked_at IS NOT NULL)",
            name="enabled_source_requires_verification",
        ),
    )

    code: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    dataset_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    dataset_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    coverage_scope: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    country_code: Mapped[str | None] = mapped_column(
        String(2),
        nullable=True,
        index=True,
    )

    region_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    coverage_description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    native_spatial_resolution: Mapped[
        str | None
    ] = mapped_column(
        String(100),
        nullable=True,
    )

    spatial_resolution_m: Mapped[
        float | None
    ] = mapped_column(
        Float,
        nullable=True,
    )

    temporal_resolution: Mapped[
        str | None
    ] = mapped_column(
        String(100),
        nullable=True,
    )

    update_frequency: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    access_method: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    endpoint_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    documentation_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    license_identifier: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    license_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    license_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    attribution: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    license_checked_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    access_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    last_verified_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    quality_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
        index=True,
    )

    variables: Mapped[list[SourceVariable]] = relationship(
        back_populates="source",
        passive_deletes="all",
    )

    acquisitions: Mapped[
        list[DataAcquisition]
    ] = relationship(
        back_populates="source",
        passive_deletes="all",
    )