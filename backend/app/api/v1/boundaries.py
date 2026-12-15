"""
GeoFarmX spatial field boundary REST API.
"""

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    status,
)

from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import (
    UserRegistrationResponse,
)

from app.schemas.boundary import (
    BoundaryCreate,
    BoundarySummary,
    BoundaryResponse,
)

from app.services.boundary_service import (
    BoundaryService,
    BoundaryNotFoundError,
)

from app.services.geometry_service import (
    InvalidBoundaryError,
)


router = APIRouter(
    prefix="/farms/{farm_id}/fields/{field_id}/boundaries",
    tags=["Geospatial Boundaries"],
)


def get_boundary_service(
    session: Session = Depends(get_auth_db),
) -> BoundaryService:

    return BoundaryService(session)


def boundary_not_found() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Farm, field or boundary not found.",
    )


@router.post(
    "",
    response_model=BoundaryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_boundary(
    farm_id: UUID,
    field_id: UUID,
    request: BoundaryCreate,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: BoundaryService
    = Depends(get_boundary_service),
) -> BoundaryResponse:

    try:

        return service.create_boundary(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            request=request,
        )

    except BoundaryNotFoundError:

        raise boundary_not_found() from None

    except InvalidBoundaryError as error:

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from None


@router.get(
    "",
    response_model=list[BoundarySummary],
)
def list_boundary_versions(
    farm_id: UUID,
    field_id: UUID,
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
    service: BoundaryService
    = Depends(get_boundary_service),
) -> list[BoundarySummary]:

    try:

        return service.list_boundary_versions(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            limit=limit,
            offset=offset,
        )

    except BoundaryNotFoundError:

        raise boundary_not_found() from None


@router.get(
    "/latest",
    response_model=BoundaryResponse,
)
def get_latest_boundary(
    farm_id: UUID,
    field_id: UUID,
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: BoundaryService
    = Depends(get_boundary_service),
) -> BoundaryResponse:

    try:

        return service.get_latest_boundary(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
        )

    except BoundaryNotFoundError:

        raise boundary_not_found() from None


@router.get(
    "/{version}",
    response_model=BoundaryResponse,
)
def get_boundary_version(
    farm_id: UUID,
    field_id: UUID,
    version: int = Path(
        ge=1,
    ),
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: BoundaryService
    = Depends(get_boundary_service),
) -> BoundaryResponse:

    try:

        return service.get_boundary_version(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            version=version,
        )

    except BoundaryNotFoundError:

        raise boundary_not_found() from None