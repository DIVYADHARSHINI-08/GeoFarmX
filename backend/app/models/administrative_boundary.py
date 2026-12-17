"""
GeoFarmX administrative boundary storage models.

Supports versioned datasets, spatial hierarchy,
source provenance and controlled dataset activation.
"""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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


class AdministrativeBoundaryDataset(Base):
    """Versioned administrative boundary dataset."""

    __tablename__ = "administrative_boundary_datasets"

    __table_args__ = (

        CheckConstraint(
            "admin_level IN (0, 1, 2)",
            name="valid_admin_level",
        ),

        CheckConstraint(
            "country_code ~ '^[A-Z]{2}$'",
            name="valid_country_code",
        ),

        CheckConstraint(
            "expected_feature_count > 0",
            name="positive_expected_count",
        ),

        CheckConstraint(
            "actual_feature_count >= 0",
            name="non_negative_actual_count",
        ),

        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="valid_sha256",
        ),

        CheckConstraint(
            "NOT is_active OR "
            "actual_feature_count = expected_feature_count",
            name="active_complete",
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
            "AND validation_status = 'validated'"
            ")",
            name="active_approved",
        ),

        CheckConstraint(
            "jsonb_typeof(provenance) = 'object'",
            name="valid_provenance",
        ),

        UniqueConstraint(
            "country_code",
            "admin_level",
            "sha256",
            name="uq_admin_dataset_version",
        ),

        Index(
            "uq_admin_dataset_active_scope",
            "country_code",
            "admin_level",
            unique=True,
            postgresql_where=text("is_active"),
        ),

        Index(
            "ix_admin_dataset_source_id",
            "source_id",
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

    country_code: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
    )

    admin_level: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
    )

    provider_boundary_id: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    dataset_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    reference_year: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    bundle_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    license_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    license_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )

    license_checked_at: Mapped[datetime | None] = (
        mapped_column(
            DateTime(timezone=True),
            nullable=True,
        )
    )

    source_attribution: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    metadata_url: Mapped[str] = mapped_column(
        Text,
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

    validation_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    provenance: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    quality_notes: Mapped[str | None] = mapped_column(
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

    boundaries: Mapped[
        list["AdministrativeBoundary"]
    ] = relationship(
        back_populates="dataset",
        passive_deletes="all",
    )


class AdministrativeBoundary(Base):
    """Individual administrative boundary geometry."""

    __tablename__ = "administrative_boundaries"

    __table_args__ = (

        UniqueConstraint(
            "dataset_id",
            "feature_code",
            name="uq_admin_boundary_feature",
        ),

        CheckConstraint(
            "length(trim(feature_code)) > 0",
            name="valid_feature_code",
        ),

        CheckConstraint(
            "length(trim(name)) > 0",
            name="valid_name",
        ),

        CheckConstraint(
            "NOT ST_IsEmpty(geometry) "
            "AND ST_IsValid(geometry)",
            name="valid_geometry",
        ),

        CheckConstraint(
            "parent_boundary_id IS NULL "
            "OR parent_boundary_id <> id",
            name="parent_not_self",
        ),

        CheckConstraint(
            "quality_status IN ("
            "'pending', "
            "'validated_candidate', "
            "'validated', "
            "'classification_review', "
            "'rejected'"
            ")",
            name="valid_quality_status",
        ),

        CheckConstraint(
            "NOT is_lookup_candidate OR ("
            "NOT classification_review_required "
            "AND quality_status IN "
            "('validated_candidate', 'validated')"
            ")",
            name="lookup_candidate_valid",
        ),

        CheckConstraint(
            "jsonb_typeof(source_properties) = 'object'",
            name="valid_source_properties",
        ),

        CheckConstraint(
            "jsonb_typeof(feature_metadata) = 'object'",
            name="valid_feature_metadata",
        ),

        Index(
            "ix_admin_boundaries_dataset_id",
            "dataset_id",
        ),

        Index(
            "ix_admin_boundaries_parent_id",
            "parent_boundary_id",
        ),

        Index(
            "ix_admin_boundaries_geometry",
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
            "administrative_boundary_datasets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    feature_code: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    parent_boundary_id: Mapped[UUID | None] = (
        mapped_column(
            Uuid(as_uuid=True),
            ForeignKey(
                "administrative_boundaries.id",
                name="fk_admin_boundary_parent",
                ondelete="RESTRICT",
            ),
            nullable=True,
        )
    )

    source_object_id: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    source_state_code: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    source_district_code: Mapped[str | None] = (
        mapped_column(
            String(50),
            nullable=True,
        )
    )

    source_properties: Mapped[dict[str, Any]] = (
        mapped_column(
            JSONB,
            nullable=False,
            default=dict,
            server_default=text("'{}'::jsonb"),
        )
    )

    feature_metadata: Mapped[dict[str, Any]] = (
        mapped_column(
            JSONB,
            nullable=False,
            default=dict,
            server_default=text("'{}'::jsonb"),
        )
    )

    geometry_repaired: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    quality_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    classification_review_required: Mapped[bool] = (
        mapped_column(
            Boolean,
            nullable=False,
            default=False,
            server_default=false(),
        )
    )

    is_lookup_candidate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    geometry: Mapped[WKBElement] = mapped_column(
        Geometry(
            geometry_type="MULTIPOLYGON",
            srid=4326,
            dimension=2,
            spatial_index=False,
        ),
        nullable=False,
    )

    dataset: Mapped[
        AdministrativeBoundaryDataset
    ] = relationship(
        back_populates="boundaries",
    )