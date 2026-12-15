"""
GeoFarmX spatial field boundary repository.
"""

import json

from uuid import UUID

from geoalchemy2 import Geography, Geometry
from geoalchemy2.elements import WKBElement

from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.models import FieldBoundary

from app.schemas.boundary import (
    BoundarySummary,
    BoundaryResponse,
    GeographicCentroid,
)


SQUARE_METRES_PER_HECTARE = 10000

SQUARE_METRES_PER_ACRE = 4046.8564224


class BoundaryRepository:
    """Database operations for versioned field boundaries."""

    def __init__(self, session: Session) -> None:

        self.session = session

    def next_version(
        self,
        field_id: UUID,
    ) -> int:
        """Calculate the next boundary version."""

        statement = select(
            func.coalesce(
                func.max(FieldBoundary.version),
                0,
            )
        ).where(
            FieldBoundary.field_id == field_id
        )

        current_version = self.session.scalar(
            statement
        )

        return int(current_version) + 1

    def create(
        self,
        *,
        field_id: UUID,
        version: int,
        geometry: WKBElement,
        source: str,
        created_by_id: UUID,
        notes: str | None,
    ) -> FieldBoundary:
        """Store a new immutable boundary version."""

        boundary = FieldBoundary(
            field_id=field_id,
            version=version,
            geometry=geometry,
            source=source,
            created_by_id=created_by_id,
            notes=notes,
        )

        self.session.add(boundary)

        self.session.flush()

        self.session.refresh(boundary)

        return boundary

    def get_latest(
        self,
        field_id: UUID,
    ) -> FieldBoundary | None:
        """Retrieve the newest boundary version."""

        statement = (
            select(FieldBoundary)
            .where(
                FieldBoundary.field_id == field_id
            )
            .order_by(
                FieldBoundary.version.desc()
            )
            .limit(1)
        )

        return self.session.scalar(statement)

    def get_by_version(
        self,
        field_id: UUID,
        version: int,
    ) -> FieldBoundary | None:
        """Retrieve a specific boundary version."""

        statement = select(FieldBoundary).where(
            FieldBoundary.field_id == field_id,
            FieldBoundary.version == version,
        )

        return self.session.scalar(statement)

    def list_versions(
        self,
        field_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[FieldBoundary]:
        """Retrieve boundary history."""

        statement = (
            select(FieldBoundary)
            .where(
                FieldBoundary.field_id == field_id
            )
            .order_by(
                FieldBoundary.version.desc()
            )
            .limit(limit)
            .offset(offset)
        )

        return list(
            self.session.scalars(statement).all()
        )

    @staticmethod
    def to_summary(
        boundary: FieldBoundary,
    ) -> BoundarySummary:

        area = float(boundary.area_m2)

        return BoundarySummary(
            id=boundary.id,
            field_id=boundary.field_id,
            version=boundary.version,
            source=boundary.source,
            notes=boundary.notes,
            area_m2=area,
            area_hectares=(
                area / SQUARE_METRES_PER_HECTARE
            ),
            area_acres=(
                area / SQUARE_METRES_PER_ACRE
            ),
        )

    def to_response(
        self,
        boundary: FieldBoundary,
    ) -> BoundaryResponse:
        """Return geometry and calculated spatial information."""

        geography = cast(
            FieldBoundary.geometry,
            Geography(
                geometry_type="MULTIPOLYGON",
                srid=4326,
            ),
        )

        centroid = cast(
            func.ST_Centroid(geography),
            Geometry(
                geometry_type="POINT",
                srid=4326,
            ),
        )

        statement = select(
            func.ST_AsGeoJSON(
                FieldBoundary.geometry,
                15,
                0,
            ).label("geometry_json"),
            func.ST_X(
                centroid
            ).label("longitude"),
            func.ST_Y(
                centroid
            ).label("latitude"),
        ).where(
            FieldBoundary.id == boundary.id
        )

        spatial = self.session.execute(
            statement
        ).one()

        summary = self.to_summary(
            boundary
        )

        return BoundaryResponse(
            **summary.model_dump(),
            geometry=json.loads(
                spatial.geometry_json
            ),
            centroid=GeographicCentroid(
                longitude=spatial.longitude,
                latitude=spatial.latitude,
            ),
            srid=4326,
        )