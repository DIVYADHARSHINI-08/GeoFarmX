"""
GeoFarmX authentication application service.

Provides user registration, login, authentication
session validation and logout functionality.
"""

from datetime import datetime, timezone
from hmac import compare_digest
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.auth_config import AuthSettings

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    hash_session_token,
    InvalidAccessTokenError,
)

from app.models import AuthSession, User

from app.repositories.role_repository import (
    RoleRepository,
)

from app.repositories.user_repository import (
    UserRepository,
)

from app.repositories.auth_session_repository import (
    AuthSessionRepository,
)

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
    UserLoginRequest,
    UserLoginResponse,
)

from app.services.role_service import (
    RoleService,
    RoleNotFoundError,
)


DEFAULT_REGISTRATION_ROLE = "farmer"


DUMMY_PASSWORD_HASH = hash_password(
    "Synthetic Dummy Credential For GeoFarmX"
)


class EmailAlreadyRegisteredError(ValueError):
    """Raised when an email is already registered."""


class RegistrationUnavailableError(RuntimeError):
    """Raised when registration cannot be completed."""


class InvalidCredentialsError(ValueError):
    """Raised when authentication credentials are invalid."""


class InvalidSessionError(ValueError):
    """Raised when an authentication session is invalid."""


class AuthService:
    """Authentication-related application workflows."""

    def __init__(
        self,
        session: Session,
        settings: AuthSettings | None = None,
    ) -> None:

        self.session = session

        self.settings = settings

        self.user_repository = UserRepository(
            session
        )

        self.role_service = RoleService(
            RoleRepository(session)
        )

        self.auth_session_repository = (
            AuthSessionRepository(session)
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

    def login(
        self,
        request: UserLoginRequest,
    ) -> UserLoginResponse:
        """Authenticate a registered user."""

        with self.session.begin():

            user = self.user_repository.get_by_email(
                request.email.lower()
            )

            stored_hash = (
                user.password_hash
                if user is not None
                else DUMMY_PASSWORD_HASH
            )

            password_valid = verify_password(
                request.password.get_secret_value(),
                stored_hash,
            )

            if (
                user is None
                or not password_valid
                or not user.is_active
            ):

                raise InvalidCredentialsError(
                    "Invalid email or password."
                )

            now = datetime.now(timezone.utc)

            session_id = uuid4()

            access_token = create_access_token(
                user_id=user.id,
                session_id=session_id,
                settings=self.settings,
            )

            self.auth_session_repository.create(
                session_id=session_id,
                user_id=user.id,
                token_hash=hash_session_token(
                    access_token.token
                ),
                created_at=now,
                expires_at=access_token.expires_at,
            )

            user.last_login_at = now

            response = UserLoginResponse(
                access_token=access_token.token,
                expires_at=access_token.expires_at,
                user=self._public_user(user),
            )

        return response

    @staticmethod
    def _public_user(
        user: User,
    ) -> UserRegistrationResponse:
        """Convert a user into a safe public response."""

        return UserRegistrationResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role.code,
            is_active=user.is_active,
        )

    def _require_authenticated_session(
        self,
        token: str,
        *,
        for_update: bool = False,
    ) -> tuple[User, AuthSession]:
        """Validate a JWT and its database session."""

        try:

            claims = decode_access_token(
                token,
                settings=self.settings,
            )

        except InvalidAccessTokenError:

            raise InvalidSessionError(
                "Invalid or expired session."
            ) from None

        auth_session = (
            self.auth_session_repository.get_by_id(
                claims.session_id,
                for_update=for_update,
            )
        )

        now = datetime.now(timezone.utc)

        if auth_session is None:

            raise InvalidSessionError(
                "Invalid or expired session."
            )

        if (
            auth_session.user_id != claims.user_id
            or auth_session.revoked_at is not None
            or auth_session.expires_at <= now
            or not compare_digest(
                auth_session.token_hash,
                hash_session_token(token),
            )
        ):

            raise InvalidSessionError(
                "Invalid or expired session."
            )

        user = self.user_repository.get_by_id(
            claims.user_id
        )

        if user is None or not user.is_active:

            raise InvalidSessionError(
                "Invalid or expired session."
            )

        return user, auth_session

    def get_current_user(
        self,
        token: str,
    ) -> UserRegistrationResponse:
        """Retrieve the currently authenticated user."""

        with self.session.begin():

            user, _ = (
                self._require_authenticated_session(
                    token
                )
            )

            response = self._public_user(user)

        return response

    def logout(self, token: str) -> None:
        """Revoke the current authenticated session."""

        with self.session.begin():

            _, auth_session = (
                self._require_authenticated_session(
                    token,
                    for_update=True,
                )
            )

            self.auth_session_repository.revoke(
                auth_session,
                datetime.now(timezone.utc),
            )