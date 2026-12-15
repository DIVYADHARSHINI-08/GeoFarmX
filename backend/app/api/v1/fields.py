"""
GeoFarmX agricultural field management REST API.
"""

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)

from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import (
    UserRegistrationResponse,
)

from app.schemas.field import (
    FieldCreate,
    FieldUpdate,
    FieldResponse,
)

from app.services.field_service import (
    FieldService,
    FieldResourceNotFoundError,
    FieldConflictError,
)


router = APIRouter(
    prefix="/farms/{farm_id}/fields",
    tags=["Field Management"],
)


def get_field_service(
    session: Session = Depends(get_auth_db),
) -> FieldService:
    """Provide the agricultural field service."""

    return FieldService(session)


def resource_not_found() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Farm or field not found.",
    )


def field_conflict() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Field data conflicts with an existing record.",
    )


@router.post(
    "",
    response_model=FieldResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_field(
    farm_id: UUID,
    request: FieldCreate,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FieldService = Depends(get_field_service),
) -> FieldResponse:
    """Register an agricultural field."""

    try:

        return service.create_field(
            owner_id=current_user.id,
            farm_id=farm_id,
            request=request,
        )

    except FieldResourceNotFoundError:

        raise resource_not_found() from None

    except FieldConflictError:

        raise field_conflict() from None


@router.get(
    "",
    response_model=list[FieldResponse],
)
def list_fields(
    farm_id: UUID,
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
        le=10000,
    ),
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FieldService = Depends(get_field_service),
) -> list[FieldResponse]:
    """List fields within an owned farm."""

    try:

        return service.list_fields(
            owner_id=current_user.id,
            farm_id=farm_id,
            limit=limit,
            offset=offset,
        )

    except FieldResourceNotFoundError:

        raise resource_not_found() from None


@router.get(
    "/{field_id}",
    response_model=FieldResponse,
)
def get_field(
    farm_id: UUID,
    field_id: UUID,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FieldService = Depends(get_field_service),
) -> FieldResponse:
    """Retrieve a single agricultural field."""

    try:

        return service.get_field(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
        )

    except FieldResourceNotFoundError:

        raise resource_not_found() from None


@router.patch(
    "/{field_id}",
    response_model=FieldResponse,
)
def update_field(
    farm_id: UUID,
    field_id: UUID,
    request: FieldUpdate,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FieldService = Depends(get_field_service),
) -> FieldResponse:
    """Update agricultural field details."""

    try:

        return service.update_field(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            request=request,
        )

    except FieldResourceNotFoundError:

        raise resource_not_found() from None

    except FieldConflictError:

        raise field_conflict() from None


@router.delete(
    "/{field_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def deactivate_field(
    farm_id: UUID,
    field_id: UUID,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FieldService = Depends(get_field_service),
) -> Response:
    """Deactivate an agricultural field."""

    try:

        service.deactivate_field(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
        )

    except FieldResourceNotFoundError:

        raise resource_not_found() from None

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )