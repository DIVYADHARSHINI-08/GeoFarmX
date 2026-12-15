"""
GeoFarmX geometry validation and normalization service.
"""

from math import isfinite

from geoalchemy2.elements import WKBElement

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.boundary import BoundaryGeometry


class InvalidBoundaryError(ValueError):
    """Raised when a spatial boundary is invalid."""


class GeometryService:
    """Validates and normalizes agricultural geometries."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def validate_and_normalize(
        self,
        geometry: BoundaryGeometry,
    ) -> WKBElement:
        """Validate GeoJSON using PostGIS."""

        geojson = geometry.model_dump_json()

        statement = text(
            """
            WITH parsed AS (
                SELECT ST_Multi(
                    ST_SetSRID(
                        ST_GeomFromGeoJSON(:geojson),
                        4326
                    )
                ) AS geom
            ),
            checked AS (
                SELECT
                    geom,
                    ST_IsValid(geom) AS valid,
                    ST_IsEmpty(geom) AS empty,
                    ST_IsValidReason(geom) AS reason
                FROM parsed
            )
            SELECT
                valid,
                empty,
                reason,
                CASE
                    WHEN valid AND NOT empty
                    THEN ST_AsEWKB(
                        ST_ForcePolygonCCW(geom)
                    )
                END AS ewkb,
                CASE
                    WHEN valid AND NOT empty
                    THEN ST_Area(
                        ST_ForcePolygonCCW(geom)::geography
                    )
                END AS area_m2
            FROM checked
            """
        )

        result = self.session.execute(
            statement,
            {
                "geojson": geojson,
            },
        ).one()

        if result.empty:

            raise InvalidBoundaryError(
                "Boundary geometry cannot be empty."
            )

        if not result.valid:

            raise InvalidBoundaryError(
                f"Invalid boundary geometry: {result.reason}"
            )

        area = float(result.area_m2 or 0)

        if not isfinite(area) or area <= 0:

            raise InvalidBoundaryError(
                "Boundary must have a positive area."
            )

        return WKBElement(
            bytes(result.ewkb),
            srid=4326,
            extended=True,
        )