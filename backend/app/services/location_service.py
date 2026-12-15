"""
GeoFarmX Location Intelligence Engine.
"""

from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.field_repository import (
    FieldRepository,
)

from app.repositories.boundary_repository import (
    BoundaryRepository,
)

from app.schemas.location import (
    GeographicPoint,
    BoundingBox,
    LocationResponse,
)

from app.services.administrative_region_service import (
    AdministrativeRegionService,
)


class LocationNotFoundError(LookupError):
    """Raised when accessible location data is unavailable."""


class LocationService:
    """Extracts spatial and administrative field context."""

    def __init__(
        self,
        session: Session,
        dataset_path: Path | None = None,
        *,
        allow_synthetic: bool = False,
    ) -> None:

        self.session = session

        self.field_repository = FieldRepository(
            session
        )

        self.boundary_repository = BoundaryRepository(
            session
        )

        self.administrative_service = (
            AdministrativeRegionService(
                session=session,
                dataset_path=dataset_path,
                allow_synthetic=allow_synthetic,
            )
        )

    def get_location(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        boundary_version: int | None = None,
    ) -> LocationResponse:
        """Retrieve the geographic context of a field."""

        with self.session.begin():

            field = self.field_repository.get_owned(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
            )

            if field is None:

                raise LocationNotFoundError(
                    "Farm, field or location not found."
                )

            if boundary_version is None:

                boundary = (
                    self.boundary_repository.get_latest(
                        field_id
                    )
                )

            else:

                boundary = (
                    self.boundary_repository.get_by_version(
                        field_id,
                        boundary_version,
                    )
                )

            if boundary is None:

                raise LocationNotFoundError(
                    "Farm, field or location not found."
                )

            statement = text(
                """
                SELECT
                    ST_XMin(
                        Box3D(geometry)
                    ) AS west,

                    ST_YMin(
                        Box3D(geometry)
                    ) AS south,

                    ST_XMax(
                        Box3D(geometry)
                    ) AS east,

                    ST_YMax(
                        Box3D(geometry)
                    ) AS north,

                    ST_X(
                        ST_Centroid(
                            geometry::geography
                        )::geometry
                    ) AS centroid_longitude,

                    ST_Y(
                        ST_Centroid(
                            geometry::geography
                        )::geometry
                    ) AS centroid_latitude,

                    ST_X(
                        ST_PointOnSurface(geometry)
                    ) AS point_longitude,

                    ST_Y(
                        ST_PointOnSurface(geometry)
                    ) AS point_latitude

                FROM field_boundaries

                WHERE id = :boundary_id
                """
            )

            spatial = self.session.execute(
                statement,
                {
                    "boundary_id": boundary.id,
                },
            ).one()

            administrative_context = (
                self.administrative_service.resolve(
                    boundary.id
                )
            )

            response = LocationResponse(
                farm_id=farm_id,
                field_id=field_id,
                boundary_id=boundary.id,
                boundary_version=boundary.version,
                srid=4326,
                area_m2=float(
                    boundary.area_m2
                ),
                centroid=GeographicPoint(
                    longitude=spatial.centroid_longitude,
                    latitude=spatial.centroid_latitude,
                ),
                representative_point=GeographicPoint(
                    longitude=spatial.point_longitude,
                    latitude=spatial.point_latitude,
                ),
                bounding_box=BoundingBox(
                    west=spatial.west,
                    south=spatial.south,
                    east=spatial.east,
                    north=spatial.north,
                ),
                administrative_context=(
                    administrative_context
                ),
            )

        return response