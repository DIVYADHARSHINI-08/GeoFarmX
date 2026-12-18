"""Versioned hydrological source datasets and basin geometries."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)

from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.db.base import Base


class HydrologicalDataset(Base):

    """Versioned and governed hydrological dataset."""

    __tablename__ = "hydrological_datasets"

    __table_args__ = (
        CheckConstraint(
            "basin_level IN (6, 8)",
            name="valid_basin_level",
        ),

        CheckConstraint(
            "region ~ '^[a-z][a-z0-9_]*$'",
            name="valid_region",
        ),

        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="valid_sha256",
        ),

        CheckConstraint(
            "expected_feature_count > 0",
            name="positive_expected_count",
        ),

        CheckConstraint(
            "actual_feature_count >= 0 "
            "AND actual_feature_count "
            "<= expected_feature_count",
            name="valid_actual_count",
        ),

        CheckConstraint(
            "archive_size_bytes > 0",
            name="positive_archive_size",
        ),

        CheckConstraint(
            "license_status IN "
            "('unknown', 'permitted', "
            "'restricted', 'prohibited')",
            name="valid_license_status",
        ),

        CheckConstraint(
            "validation_status IN "
            "('pending', 'validated', 'rejected')",
            name="valid_validation_status",
        ),

        CheckConstraint(
            "NOT is_active OR ("
            "license_status = 'permitted' "
            "AND license_checked_at IS NOT NULL "
            "AND validation_status = 'validated' "
            "AND actual_feature_count "
            "= expected_feature_count"
            ")",
            name="active_approved",
        ),

        CheckConstraint(
            "jsonb_typeof(provenance) = 'object'",
            name="valid_provenance",
        ),

        UniqueConstraint(
            "source_id",
            "region",
            "basin_level",
            "dataset_version",
            "sha256",
            name="uq_hydrological_dataset_version",
        ),

        Index(
            "ix_hydrological_datasets_source_id",
            "source_id",
        ),

        Index(
            "uq_hydrological_dataset_active_scope",
            "source_id",
            "region",
            "basin_level",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "data_sources.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    dataset_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    dataset_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    region: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    basin_level: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
    )

    archive_filename: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    download_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    archive_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    expected_feature_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    actual_feature_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    license_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    license_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    license_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    license_checked_at: Mapped[
        datetime | None
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    source_attribution: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    validation_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    provenance: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    quality_notes: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    basins: Mapped[
        list["HydrologicalBasin"]
    ] = relationship(
        back_populates="dataset",
        passive_deletes="all",
    )


class HydrologicalBasin(Base):

    """Individual HydroBASINS watershed polygon."""

    __tablename__ = "hydrological_basins"

    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "basin_id",
            name="uq_hydrological_basin_identifier",
        ),

        CheckConstraint(
            "basin_id ~ '^[0-9]{10}$'",
            name="valid_basin_id",
        ),

        CheckConstraint(
            "pfaf_id ~ '^([0-9]{6}|[0-9]{8})$'",
            name="valid_pfaf_id",
        ),

        CheckConstraint(
            "sub_basin_area_km2 IS NULL OR ("
            "sub_basin_area_km2 >= 0 AND "
            "sub_basin_area_km2 < 'Infinity'::float8"
            ")",
            name="valid_sub_basin_area",
        ),

        CheckConstraint(
            "upstream_area_km2 IS NULL OR ("
            "upstream_area_km2 >= 0 AND "
            "upstream_area_km2 < 'Infinity'::float8"
            ")",
            name="valid_upstream_area",
        ),

        CheckConstraint(
            "endorheic_indicator IS NULL "
            "OR endorheic_indicator IN (0, 1, 2)",
            name="valid_endorheic_indicator",
        ),

        CheckConstraint(
            "coastal_indicator IS NULL "
            "OR coastal_indicator IN (0, 1)",
            name="valid_coastal_indicator",
        ),

        CheckConstraint(
            "NOT ST_IsEmpty(geometry) "
            "AND ST_IsValid(geometry)",
            name="valid_geometry",
        ),

        CheckConstraint(
            "jsonb_typeof(source_properties) = 'object'",
            name="valid_source_properties",
        ),

        Index(
            "ix_hydrological_basins_dataset_id",
            "dataset_id",
        ),

        Index(
            "ix_hydrological_basins_pfaf_id",
            "pfaf_id",
        ),

        Index(
            "ix_hydrological_basins_geometry",
            "geometry",
            postgresql_using="gist",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    dataset_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "hydrological_datasets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    basin_id: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    pfaf_id: Mapped[str] = mapped_column(
        String(12),
        nullable=False,
    )

    next_downstream_id: Mapped[
        str | None
    ] = mapped_column(
        String(20),
        nullable=True,
    )

    main_basin_id: Mapped[
        str | None
    ] = mapped_column(
        String(20),
        nullable=True,
    )

    sub_basin_area_km2: Mapped[
        float | None
    ] = mapped_column(
        Float,
        nullable=True,
    )

    upstream_area_km2: Mapped[
        float | None
    ] = mapped_column(
        Float,
        nullable=True,
    )

    endorheic_indicator: Mapped[
        int | None
    ] = mapped_column(
        SmallInteger,
        nullable=True,
    )

    coastal_indicator: Mapped[
        int | None
    ] = mapped_column(
        SmallInteger,
        nullable=True,
    )

    source_properties: Mapped[
        dict[str, Any]
    ] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    geometry: Mapped[
        WKBElement
    ] = mapped_column(
        Geometry(
            geometry_type="MULTIPOLYGON",
            srid=4326,
            dimension=2,
            spatial_index=False,
        ),
        nullable=False,
    )

    dataset: Mapped[
        HydrologicalDataset
    ] = relationship(
        back_populates="basins",
    )
