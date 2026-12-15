"""
GeoFarmX field boundary application service.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.farm_repository import (
    FarmRepository,
)

from app.repositories.field_repository import (
    FieldRepository,
)

from app.repositories.boundary_repository import (
    BoundaryRepository,
)

from app.schemas.boundary import (
    BoundaryCreate,
    BoundarySummary,
    BoundaryResponse,
)

from app.services.geometry_service import (
    GeometryService,
)


class BoundaryNotFoundError(LookupError):
    """Raised when an accessible resource cannot be found."""


class BoundaryService:
    """Application workflows for field boundaries."""

    def __init__(self, session: Session) -> None:

        self.session = session

        self.farm_repository = FarmRepository(
            session
        )

        self.field_repository = FieldRepository(
            session
        )

        self.boundary_repository = BoundaryRepository(
            session
        )

        self.geometry_service = GeometryService(
            session
        )

    def _require_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        for_update: bool = False,
    ) -> None:
        """Verify access to the parent farm and field."""

        if for_update:

            farm = self.farm_repository.get_owned(
                owner_id=owner_id,
                farm_id=farm_id,
                for_update=True,
            )

            if farm is None:

                raise BoundaryNotFoundError(
                    "Farm, field or boundary not found."
                )

        field = self.field_repository.get_owned(
            owner_id=owner_id,
            farm_id=farm_id,
            field_id=field_id,
            for_update=for_update,
        )

        if field is None:

            raise BoundaryNotFoundError(
                "Farm, field or boundary not found."
            )

    def create_boundary(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        request: BoundaryCreate,
    ) -> BoundaryResponse:
        """Register a new field boundary version."""

        with self.session.begin():

            self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
                for_update=True,
            )

            geometry = (
                self.geometry_service
                .validate_and_normalize(
                    request.geometry
                )
            )

            version = (
                self.boundary_repository.next_version(
                    field_id
                )
            )

            boundary = self.boundary_repository.create(
                field_id=field_id,
                version=version,
                geometry=geometry,
                source=request.source,
                created_by_id=owner_id,
                notes=request.notes,
            )

            response = (
                self.boundary_repository.to_response(
                    boundary
                )
            )

        return response

    def get_latest_boundary(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
    ) -> BoundaryResponse:
        """Retrieve the latest registered boundary."""

        with self.session.begin():

            self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
            )

            boundary = (
                self.boundary_repository.get_latest(
                    field_id
                )
            )

            if boundary is None:

                raise BoundaryNotFoundError(
                    "Farm, field or boundary not found."
                )

            response = (
                self.boundary_repository.to_response(
                    boundary
                )
            )

        return response

    def get_boundary_version(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        version: int,
    ) -> BoundaryResponse:
        """Retrieve a historical field boundary."""

        with self.session.begin():

            self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
            )

            boundary = (
                self.boundary_repository.get_by_version(
                    field_id,
                    version,
                )
            )

            if boundary is None:

                raise BoundaryNotFoundError(
                    "Farm, field or boundary not found."
                )

            response = (
                self.boundary_repository.to_response(
                    boundary
                )
            )

        return response

    def list_boundary_versions(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[BoundarySummary]:
        """Retrieve historical boundary summaries."""

        with self.session.begin():

            self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
            )

            boundaries = (
                self.boundary_repository.list_versions(
                    field_id,
                    limit=limit,
                    offset=offset,
                )
            )

            response = [
                self.boundary_repository.to_summary(
                    boundary
                )
                for boundary in boundaries
            ]

        return response