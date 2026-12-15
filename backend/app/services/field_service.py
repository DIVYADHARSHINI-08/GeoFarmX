"""
GeoFarmX agricultural field management service.
"""

from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Field

from app.repositories.farm_repository import (
    FarmRepository,
)

from app.repositories.field_repository import (
    FieldRepository,
)

from app.schemas.field import (
    FieldCreate,
    FieldUpdate,
    FieldResponse,
)


class FieldResourceNotFoundError(LookupError):
    """Raised when an accessible farm or field is missing."""


class FieldConflictError(ValueError):
    """Raised when field data conflicts with existing records."""


class FieldService:
    """Application workflows for agricultural fields."""

    def __init__(self, session: Session) -> None:

        self.session = session

        self.farm_repository = FarmRepository(
            session
        )

        self.field_repository = FieldRepository(
            session
        )

    @contextmanager
    def _write_transaction(self):
        """Manage field write transactions."""

        try:

            with self.session.begin():

                yield

        except IntegrityError as error:

            sqlstate = (
                getattr(error.orig, "sqlstate", None)
                or getattr(error.orig, "pgcode", None)
            )

            if sqlstate == "23505":

                raise FieldConflictError(
                    "Field data conflicts with an existing record."
                ) from None

            raise

    def _require_farm(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        for_update: bool = False,
    ) -> None:
        """Verify ownership and active parent farm status."""

        farm = self.farm_repository.get_owned(
            owner_id=owner_id,
            farm_id=farm_id,
            for_update=for_update,
        )

        if farm is None:

            raise FieldResourceNotFoundError(
                "Farm or field not found."
            )

    def _require_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        for_update: bool = False,
    ) -> Field:
        """Retrieve an authorized active field."""

        field = self.field_repository.get_owned(
            owner_id=owner_id,
            farm_id=farm_id,
            field_id=field_id,
            for_update=for_update,
        )

        if field is None:

            raise FieldResourceNotFoundError(
                "Farm or field not found."
            )

        return field

    def create_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        request: FieldCreate,
    ) -> FieldResponse:
        """Register a field inside an owned farm."""

        with self._write_transaction():

            self._require_farm(
                owner_id=owner_id,
                farm_id=farm_id,
                for_update=True,
            )

            field = self.field_repository.create(
                farm_id=farm_id,
                name=request.name,
                description=request.description,
            )

            response = FieldResponse.model_validate(
                field
            )

        return response

    def list_fields(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[FieldResponse]:
        """List active fields within an owned farm."""

        with self.session.begin():

            self._require_farm(
                owner_id=owner_id,
                farm_id=farm_id,
            )

            fields = self.field_repository.list_owned(
                owner_id=owner_id,
                farm_id=farm_id,
                limit=limit,
                offset=offset,
            )

            response = [
                FieldResponse.model_validate(field)
                for field in fields
            ]

        return response

    def get_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
    ) -> FieldResponse:
        """Retrieve an agricultural field."""

        with self.session.begin():

            field = self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
            )

            response = FieldResponse.model_validate(
                field
            )

        return response

    def update_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
        request: FieldUpdate,
    ) -> FieldResponse:
        """Partially update an owned field."""

        with self._write_transaction():

            self._require_farm(
                owner_id=owner_id,
                farm_id=farm_id,
                for_update=True,
            )

            field = self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
                for_update=True,
            )

            changes = request.model_dump(
                exclude_unset=True
            )

            for key, value in changes.items():

                setattr(
                    field,
                    key,
                    value,
                )

            updated_field = self.field_repository.save(
                field
            )

            response = FieldResponse.model_validate(
                updated_field
            )

        return response

    def deactivate_field(
        self,
        *,
        owner_id: UUID,
        farm_id: UUID,
        field_id: UUID,
    ) -> None:
        """Deactivate an owned agricultural field."""

        with self._write_transaction():

            self._require_farm(
                owner_id=owner_id,
                farm_id=farm_id,
                for_update=True,
            )

            field = self._require_field(
                owner_id=owner_id,
                farm_id=farm_id,
                field_id=field_id,
                for_update=True,
            )

            self.field_repository.deactivate(
                field
            )