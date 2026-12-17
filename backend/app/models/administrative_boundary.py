from datetime import datetime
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

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.db.base import Base


class AdministrativeBoundaryDataset(Base):
    """
    Versioned administrative boundary dataset.
    """

    __tablename__ = (
        "administrative_boundary_datasets"
    )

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


    license_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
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
    """
    Individual administrative boundary geometry.
    """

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

        Index(
            "ix_admin_boundaries_dataset_id",
            "dataset_id",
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