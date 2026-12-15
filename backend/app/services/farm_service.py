"""
GeoFarmX farm management application service.
"""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories.farm_repository import (
    FarmRepository,
)

from app.schemas.farm import (
    FarmCreate,
    FarmUpdate,
    FarmResponse,
)


class FarmNotFoundError(LookupError):
    """Raised when an accessible farm cannot be found."""


class FarmConflictError(ValueError):
    """Raised when a farm uniqueness conflict occurs."""


class FarmService:
    """Application workflows for farm management."""

    def __init__(self, session: Session) -> None:

        self.session = session

        self.repository = FarmRepository(
            session
        )

    @staticmethod
    def _is_unique_violation(
        error: IntegrityError,
    ) -> bool:

        sqlstate = (
            getattr(error.orig, "sqlstate", None)
            or getattr(error.orig, "pgcode", None)
        )

        return sqlstate == "23505"

    def create_farm(
        self,
        *,
        owner_id: UUID,
        request: FarmCreate,
    ) -> FarmResponse:
        """Register a farm for the authenticated user."""

        try:

            with self.session.begin():

                farm = self.repository.create(
                    owner_id=owner_id,
                    name=request.name,
                    description=request.description,
                )

                response = FarmResponse.model_validate(
                    farm
                )

        except IntegrityError as error:

            if self._is_unique_violation(error):

                raise FarmConflictError(
                    "Farm data conflicts with an existing record."
                ) from None

            raise

        return response

    def list_farms(
        self,
        *,
        owner_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[FarmResponse]:
        """Retrieve the authenticated user's farms."""

        with self.session.begin():

            farms = self.repository.list_owned(
                owner_id=owner_id,
                limit=limit,
                offset=offset,
            )

            response = [
                FarmResponse.model_validate(farm)
                for farm in farms
            ]

        return response

    def get_farm(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
    ) -> FarmResponse:
        """Retrieve a single owned farm."""

        with self.session.begin():

            farm = self.repository.get_owned(
                farm_id=farm_id,
                owner_id=owner_id,
            )

            if farm is None:

                raise FarmNotFoundError(
                    "Farm not found."
                )

            response = FarmResponse.model_validate(
                farm
            )

        return response

    def update_farm(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        request: FarmUpdate,
    ) -> FarmResponse:
        """Update an active farm owned by the user."""

        try:

            with self.session.begin():

                farm = self.repository.get_owned(
                    farm_id=farm_id,
                    owner_id=owner_id,
                    for_update=True,
                )

                if farm is None:

                    raise FarmNotFoundError(
                        "Farm not found."
                    )

                changes = request.model_dump(
                    exclude_unset=True
                )

                for key, value in changes.items():

                    setattr(
                        farm,
                        key,
                        value,
                    )

                updated_farm = self.repository.save(
                    farm
                )

                response = FarmResponse.model_validate(
                    updated_farm
                )

        except IntegrityError as error:

            if self._is_unique_violation(error):

                raise FarmConflictError(
                    "Farm data conflicts with an existing record."
                ) from None

            raise

        return response

    def deactivate_farm(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
    ) -> None:
        """Deactivate an owned farm."""

        with self.session.begin():

            farm = self.repository.get_owned(
                farm_id=farm_id,
                owner_id=owner_id,
                for_update=True,
            )

            if farm is None:

                raise FarmNotFoundError(
                    "Farm not found."
                )

            self.repository.deactivate(farm)