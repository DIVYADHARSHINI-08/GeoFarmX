"""
GeoFarmX geospatial boundary schemas.
"""

from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


MAX_VERTICES = 10000


Coordinate = Annotated[
    float,
    Field(
        strict=True,
        allow_inf_nan=False,
    ),
]


Position = tuple[Coordinate, Coordinate]

LinearRing = list[Position]

PolygonCoordinates = list[LinearRing]


def validate_polygons(
    polygons: list[PolygonCoordinates],
) -> None:
    """Validate supported agricultural polygon coordinates."""

    if not polygons:

        raise ValueError(
            "Boundary must contain at least one polygon."
        )

    vertex_count = 0

    longitudes = []

    for polygon in polygons:

        if not polygon:

            raise ValueError(
                "Each polygon must contain an exterior ring."
            )

        for ring in polygon:

            if len(ring) < 4:

                raise ValueError(
                    "Each ring must contain at least four positions."
                )

            if ring[0] != ring[-1]:

                raise ValueError(
                    "Polygon rings must be closed."
                )

            if len(set(ring[:-1])) < 3:

                raise ValueError(
                    "A ring requires three distinct vertices."
                )

            vertex_count += len(ring)

            if vertex_count > MAX_VERTICES:

                raise ValueError(
                    "Boundary exceeds the maximum vertex limit."
                )

            for longitude, latitude in ring:

                if not (
                    isfinite(longitude)
                    and isfinite(latitude)
                ):

                    raise ValueError(
                        "Coordinates must be finite numbers."
                    )

                if not -180 <= longitude <= 180:

                    raise ValueError(
                        "Longitude must be between -180 and 180."
                    )

                if not -90 < latitude < 90:

                    raise ValueError(
                        "Latitude must be between -90 and 90, "
                        "excluding the poles."
                    )

                longitudes.append(longitude)

    if max(longitudes) - min(longitudes) >= 180:

        raise ValueError(
            "Antimeridian-crossing and very wide boundaries "
            "are not supported in this prototype."
        )


class PolygonGeometry(BaseModel):
    """GeoJSON Polygon representation."""

    model_config = ConfigDict(
        extra="forbid",
    )

    type: Literal["Polygon"]

    coordinates: PolygonCoordinates

    @model_validator(mode="after")
    def validate_geometry(self):

        validate_polygons(
            [self.coordinates]
        )

        return self


class MultiPolygonGeometry(BaseModel):
    """GeoJSON MultiPolygon representation."""

    model_config = ConfigDict(
        extra="forbid",
    )

    type: Literal["MultiPolygon"]

    coordinates: list[PolygonCoordinates]

    @model_validator(mode="after")
    def validate_geometry(self):

        validate_polygons(
            self.coordinates
        )

        return self


BoundaryGeometry = Annotated[
    PolygonGeometry | MultiPolygonGeometry,
    Field(discriminator="type"),
]


class BoundaryCreate(BaseModel):
    """Request for registering a new boundary version."""

    model_config = ConfigDict(
        extra="forbid",
    )

    geometry: BoundaryGeometry

    source: Literal[
        "drawn",
        "uploaded",
    ] = "drawn"

    notes: str | None = Field(
        default=None,
        max_length=1000,
    )


class GeographicCentroid(BaseModel):
    """Calculated geographic centroid."""

    longitude: float

    latitude: float


class BoundarySummary(BaseModel):
    """Summary of a stored boundary version."""

    id: UUID

    field_id: UUID

    version: int

    source: str

    notes: str | None

    area_m2: float

    area_hectares: float

    area_acres: float


class BoundaryResponse(BoundarySummary):
    """Detailed agricultural field boundary response."""

    geometry: dict

    centroid: GeographicCentroid

    srid: Literal[4326] = 4326