
"""
GeoFarmX location intelligence schemas.
"""

from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from app.schemas.boundary import BoundaryGeometry


class GeographicPoint(BaseModel):
    """Geographic longitude and latitude."""

    longitude: float

    latitude: float


class BoundingBox(BaseModel):
    """Spatial extent of an agricultural field."""

    west: float

    south: float

    east: float

    north: float


class AdministrativeSource(BaseModel):
    """Provenance of administrative boundary data."""

    model_config = ConfigDict(
        extra="forbid",
    )

    provider: str

    dataset_name: str

    version: str

    license: str

    source_url: str | None = None

    is_synthetic: bool


class AdministrativeRegion(BaseModel):
    """Administrative region properties."""

    model_config = ConfigDict(
        extra="forbid",
    )

    country_code: str = Field(
        pattern=r"^[A-Z]{2}$",
    )

    country: str

    state: str | None = None

    district: str | None = None


class AdministrativeFeature(BaseModel):
    """GeoJSON administrative boundary feature."""

    model_config = ConfigDict(
        extra="forbid",
    )

    type: Literal["Feature"]

    properties: AdministrativeRegion

    geometry: BoundaryGeometry


class AdministrativeDataset(BaseModel):
    """Local administrative boundary dataset."""

    model_config = ConfigDict(
        extra="forbid",
    )

    type: Literal["FeatureCollection"]

    metadata: AdministrativeSource

    features: list[AdministrativeFeature] = Field(
        min_length=1,
        max_length=100,
    )


class AdministrativeLevelSource(BaseModel):
    """Provenance of an identified administrative level."""

    model_config = ConfigDict(
        extra="forbid",
    )

    admin_level: Literal[0, 1, 2]

    dataset_id: UUID

    source_id: UUID

    boundary_id: UUID

    feature_code: str

    provider: str

    dataset_name: str

    version: str

    license: str

    source_url: str | None = None

    sha256: str

    is_synthetic: bool


class AdministrativeContext(BaseModel):
    """Result of administrative region identification."""

    status: Literal[
        "not_configured",
        "resolved",
        "unresolved",
        "ambiguous",
    ]

    region: AdministrativeRegion | None = None

    source: AdministrativeSource | None = None

    candidate_count: int = 0

    method: Literal[
        "whole_field_coverage"
    ] = "whole_field_coverage"

    resolved_level: Literal[0, 1, 2] | None = None

    reason: str | None = None

    level_sources: list[
        AdministrativeLevelSource
    ] = Field(
        default_factory=list,
    )


class LocationResponse(BaseModel):
    """Complete spatial location context of a field."""

    farm_id: UUID

    field_id: UUID

    boundary_id: UUID

    boundary_version: int

    srid: Literal[4326] = 4326

    area_m2: float

    centroid: GeographicPoint

    representative_point: GeographicPoint

    bounding_box: BoundingBox

    administrative_context: AdministrativeContext
