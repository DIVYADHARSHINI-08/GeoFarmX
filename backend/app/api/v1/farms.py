"""
GeoFarmX farm management REST API.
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

from app.schemas.farm import (
    FarmCreate,
    FarmUpdate,
    FarmResponse,
)

from app.services.farm_service import (
    FarmService,
    FarmNotFoundError,
    FarmConflictError,
)


router = APIRouter(
    prefix="/farms",
    tags=["Farm Management"],
)


def get_farm_service(
    session: Session = Depends(get_auth_db),
) -> FarmService:
    """Provide the farm application service."""

    return FarmService(session)


def farm_not_found() -> HTTPException:
    """Return a consistent farm lookup error."""

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Farm not found.",
    )


def farm_conflict() -> HTTPException:
    """Return a consistent farm conflict error."""

    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Farm data conflicts with an existing record.",
    )


@router.post(
    "",
    response_model=FarmResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_farm(
    request: FarmCreate,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FarmService = Depends(get_farm_service),
) -> FarmResponse:
    """Register a new farm."""

    try:

        return service.create_farm(
            owner_id=current_user.id,
            request=request,
        )

    except FarmConflictError:

        raise farm_conflict() from None


@router.get(
    "",
    response_model=list[FarmResponse],
)
def list_farms(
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
    service: FarmService = Depends(get_farm_service),
) -> list[FarmResponse]:
    """Retrieve farms owned by the authenticated user."""

    return service.list_farms(
        owner_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{farm_id}",
    response_model=FarmResponse,
)
def get_farm(
    farm_id: UUID,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FarmService = Depends(get_farm_service),
) -> FarmResponse:
    """Retrieve an owned farm."""

    try:

        return service.get_farm(
            owner_id=current_user.id,
            farm_id=farm_id,
        )

    except FarmNotFoundError:

        raise farm_not_found() from None


@router.patch(
    "/{farm_id}",
    response_model=FarmResponse,
)
def update_farm(
    farm_id: UUID,
    request: FarmUpdate,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FarmService = Depends(get_farm_service),
) -> FarmResponse:
    """Partially update an owned farm."""

    try:

        return service.update_farm(
            owner_id=current_user.id,
            farm_id=farm_id,
            request=request,
        )

    except FarmNotFoundError:

        raise farm_not_found() from None

    except FarmConflictError:

        raise farm_conflict() from None


@router.delete(
    "/{farm_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def deactivate_farm(
    farm_id: UUID,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: FarmService = Depends(get_farm_service),
) -> Response:
    """Deactivate a farm owned by the user."""

    try:

        service.deactivate_farm(
            owner_id=current_user.id,
            farm_id=farm_id,
        )

    except FarmNotFoundError:

        raise farm_not_found() from None

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )