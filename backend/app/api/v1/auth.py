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
from fastapi import Response

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)

from app.schemas.auth import (
    UserLoginRequest,
    UserLoginResponse,
)

from app.services.auth_service import (
    InvalidCredentialsError,
    InvalidSessionError,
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

bearer_scheme = HTTPBearer(
    auto_error=False,
    bearerFormat="JWT",
)


def unauthorized_error() -> HTTPException:
    """Return a consistent authentication error."""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials.",
        headers={
            "WWW-Authenticate": "Bearer",
            "Cache-Control": "no-store",
        },
    )


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None
    = Depends(bearer_scheme),
) -> str:
    """Extract a bearer access token."""

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):

        raise unauthorized_error()

    return credentials.credentials


@router.post(
    "/login",
    response_model=UserLoginResponse,
    status_code=status.HTTP_200_OK,
)
def login_user(
    request: UserLoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> UserLoginResponse:
    """Authenticate a user and issue an access token."""

    try:

        result = service.login(request)

        response.headers["Cache-Control"] = "no-store"

        return result

    except InvalidCredentialsError:

        raise unauthorized_error() from None


@router.get(
    "/me",
    response_model=UserRegistrationResponse,
)
def get_current_user(
    response: Response,
    token: str = Depends(get_bearer_token),
    service: AuthService = Depends(get_auth_service),
) -> UserRegistrationResponse:
    """Return the authenticated user's profile."""

    try:

        result = service.get_current_user(token)

        response.headers["Cache-Control"] = "no-store"

        return result

    except InvalidSessionError:

        raise unauthorized_error() from None


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def logout_user(
    token: str = Depends(get_bearer_token),
    service: AuthService = Depends(get_auth_service),
) -> Response:
    """Revoke the current authenticated session."""

    try:

        service.logout(token)

    except InvalidSessionError:

        raise unauthorized_error() from None

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={
            "Cache-Control": "no-store",
        },
    )