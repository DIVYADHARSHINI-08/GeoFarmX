"""
GeoFarmX administrator API endpoints.
"""

from fastapi import APIRouter, Depends, Response

from sqlalchemy.orm import Session

from app.api.authorization import require_admin

from app.api.v1.auth import get_auth_db

from app.repositories.role_repository import (
    RoleRepository,
)

from app.schemas.auth import (
    UserRegistrationResponse,
)

from app.schemas.role import RoleResponse

from app.services.role_service import RoleService


router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
)


def get_role_service(
    session: Session = Depends(get_auth_db),
) -> RoleService:
    """Provide the role application service."""

    return RoleService(
        RoleRepository(session)
    )


@router.get(
    "/roles",
    response_model=list[RoleResponse],
)
def list_application_roles(
    response: Response,
    current_user: UserRegistrationResponse
    = Depends(require_admin),
    service: RoleService = Depends(get_role_service),
) -> list[RoleResponse]:
    """Retrieve application roles as an administrator."""

    response.headers["Cache-Control"] = "no-store"

    roles = service.list_roles()

    return [
        RoleResponse.model_validate(role)
        for role in roles
    ]