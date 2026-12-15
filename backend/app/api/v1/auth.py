"""
GeoFarmX authentication API endpoints.
"""

from collections.abc import Generator

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)

from fastapi.exceptions import RequestValidationError

from fastapi.routing import APIRoute

from sqlalchemy.orm import Session

from app.db.session import get_engine

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.services.auth_service import (
    AuthService,
    EmailAlreadyRegisteredError,
    RegistrationUnavailableError,
)


class AuthValidationRoute(APIRoute):
    """Prevent sensitive input from appearing in errors."""

    def get_route_handler(self):

        original_handler = super().get_route_handler()

        async def safe_handler(request: Request):

            try:

                return await original_handler(
                    request
                )

            except RequestValidationError:

                raise HTTPException(
                    status_code=422,
                    detail="Invalid authentication request.",
                ) from None

        return safe_handler


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
    route_class=AuthValidationRoute,
)


def get_auth_db() -> Generator[Session, None, None]:
    """Provide a database session for authentication."""

    with Session(get_engine()) as session:

        yield session


def get_auth_service(
    session: Session = Depends(get_auth_db),
) -> AuthService:
    """Provide the authentication application service."""

    return AuthService(session)


@router.post(
    "/register",
    response_model=UserRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    request: UserRegistrationRequest,
    service: AuthService = Depends(get_auth_service),
) -> UserRegistrationResponse:
    """Create a new application user."""

    try:

        return service.register(request)

    except EmailAlreadyRegisteredError:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration could not be completed.",
        ) from None

    except RegistrationUnavailableError:

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration is temporarily unavailable.",
        ) from None