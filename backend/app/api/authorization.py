"""
GeoFarmX reusable authentication and authorization
dependencies.
"""

from fastapi import Depends, HTTPException, status

from app.api.v1.auth import (
    get_auth_service,
    get_bearer_token,
    unauthorized_error,
)

from app.schemas.auth import (
    UserRegistrationResponse,
)

from app.services.auth_service import (
    AuthService,
    InvalidSessionError,
)


ROLE_FARMER = "farmer"

ROLE_ADMIN = "admin"


def get_authenticated_user(
    token: str = Depends(get_bearer_token),
    service: AuthService = Depends(get_auth_service),
) -> UserRegistrationResponse:
    """Resolve the authenticated application user."""

    try:

        user = service.get_current_user(token)

    except InvalidSessionError:

        raise unauthorized_error() from None

    if not user.is_active:

        raise unauthorized_error()

    return user


def require_roles(*allowed_roles: str):
    """Create a dependency requiring specific roles."""

    permitted_roles = frozenset(
        allowed_roles
    )

    if not permitted_roles:

        raise ValueError(
            "At least one permitted role is required."
        )

    def role_checker(
        user: UserRegistrationResponse
        = Depends(get_authenticated_user),
    ) -> UserRegistrationResponse:

        if user.role not in permitted_roles:

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions.",
                headers={
                    "Cache-Control": "no-store",
                },
            )

        return user

    return role_checker


require_farmer = require_roles(
    ROLE_FARMER
)


require_admin = require_roles(
    ROLE_ADMIN
)