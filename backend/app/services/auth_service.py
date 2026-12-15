"""
GeoFarmX authentication application service.
"""

from sqlalchemy.orm import Session

from app.core.security import hash_password

from app.repositories.role_repository import (
    RoleRepository,
)

from app.repositories.user_repository import (
    UserRepository,
)

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.services.role_service import (
    RoleService,
    RoleNotFoundError,
)


DEFAULT_REGISTRATION_ROLE = "farmer"


class EmailAlreadyRegisteredError(ValueError):
    """Raised when an email is already registered."""


class RegistrationUnavailableError(RuntimeError):
    """Raised when registration cannot be completed."""


class AuthService:
    """Authentication-related application workflows."""

    def __init__(self, session: Session) -> None:

        self.session = session

        self.user_repository = UserRepository(
            session
        )

        self.role_service = RoleService(
            RoleRepository(session)
        )

    def register(
        self,
        request: UserRegistrationRequest,
    ) -> UserRegistrationResponse:
        """Register a new GeoFarmX user."""

        email = request.email.lower()

        with self.session.begin():

            existing_user = (
                self.user_repository.get_by_email(
                    email
                )
            )

            if existing_user is not None:

                raise EmailAlreadyRegisteredError(
                    "Email is already registered."
                )

            try:

                role = self.role_service.require_role(
                    DEFAULT_REGISTRATION_ROLE
                )

            except RoleNotFoundError:

                raise RegistrationUnavailableError(
                    "Registration is unavailable."
                ) from None

            password_hash = hash_password(
                request.password.get_secret_value()
            )

            user = (
                self.user_repository
                .create_if_email_available(
                    full_name=request.full_name,
                    email=email,
                    password_hash=password_hash,
                    role_id=role.id,
                )
            )

            if user is None:

                raise EmailAlreadyRegisteredError(
                    "Email is already registered."
                )

            response = UserRegistrationResponse(
                id=user.id,
                full_name=user.full_name,
                email=user.email,
                role=role.code,
                is_active=user.is_active,
            )

        return response