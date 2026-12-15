"""
GeoFarmX authentication security utilities.

Provides Argon2id password hashing, password verification,
JWT generation, JWT validation and token fingerprinting.
"""

import hashlib

from dataclasses import dataclass, field

from datetime import datetime, timedelta, timezone

from uuid import UUID, uuid4

import jwt

from argon2 import PasswordHasher

from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
)

from argon2.low_level import Type

from app.core.auth_config import (
    AuthSettings,
    get_auth_settings,
)


JWT_ALGORITHM = "HS256"

MIN_PASSWORD_LENGTH = 15

MAX_PASSWORD_LENGTH = 128


password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


class InvalidAccessTokenError(ValueError):
    """Raised when an access token cannot be validated."""


@dataclass(frozen=True)
class AccessToken:
    """Generated authentication token."""

    token: str = field(repr=False)

    expires_at: datetime


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated access token claims."""

    user_id: UUID

    session_id: UUID

    token_id: UUID

    expires_at: datetime


def validate_password(password: str) -> None:
    """Validate password length without modifying the value."""

    if len(password) < MIN_PASSWORD_LENGTH:

        raise ValueError(
            f"Password must contain at least "
            f"{MIN_PASSWORD_LENGTH} characters."
        )

    if len(password) > MAX_PASSWORD_LENGTH:

        raise ValueError(
            f"Password must not exceed "
            f"{MAX_PASSWORD_LENGTH} characters."
        )


def hash_password(password: str) -> str:
    """Generate an Argon2id password hash."""

    validate_password(password)

    return password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    """Safely verify a password against its stored hash."""

    if len(password) > MAX_PASSWORD_LENGTH:
        return False

    try:
        return password_hasher.verify(
            password_hash,
            password,
        )

    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Determine whether stored hashing parameters are outdated."""

    return password_hasher.check_needs_rehash(
        password_hash
    )


def create_access_token(
    user_id: UUID,
    session_id: UUID,
    settings: AuthSettings | None = None,
) -> AccessToken:
    """Generate a signed and time-limited access token."""

    settings = settings or get_auth_settings()

    now = datetime.now(timezone.utc).replace(
        microsecond=0
    )

    expires_at = now + timedelta(
        minutes=settings.access_token_minutes
    )

    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid4()),
        "iss": settings.issuer,
        "aud": settings.audience,
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "token_use": "access",
    }

    signing_key = bytes.fromhex(
        settings.secret_key.get_secret_value()
    )

    token = jwt.encode(
        payload,
        signing_key,
        algorithm=JWT_ALGORITHM,
    )

    return AccessToken(
        token=token,
        expires_at=expires_at,
    )


def decode_access_token(
    token: str,
    settings: AuthSettings | None = None,
) -> AccessTokenClaims:
    """Validate an access token and return typed claims."""

    settings = settings or get_auth_settings()

    signing_key = bytes.fromhex(
        settings.secret_key.get_secret_value()
    )

    try:

        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[JWT_ALGORITHM],
            issuer=settings.issuer,
            audience=settings.audience,
            options={
                "require": [
                    "sub",
                    "sid",
                    "jti",
                    "iss",
                    "aud",
                    "iat",
                    "nbf",
                    "exp",
                    "token_use",
                ],
                "strict_aud": True,
            },
        )

        if payload["token_use"] != "access":

            raise InvalidAccessTokenError(
                "Invalid access token."
            )

        return AccessTokenClaims(
            user_id=UUID(payload["sub"]),
            session_id=UUID(payload["sid"]),
            token_id=UUID(payload["jti"]),
            expires_at=datetime.fromtimestamp(
                payload["exp"],
                tz=timezone.utc,
            ),
        )

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError,
        OSError,
    ):

        raise InvalidAccessTokenError(
            "Invalid or expired access token."
        ) from None


def hash_session_token(token: str) -> str:
    """Create a SHA-256 fingerprint for session storage."""

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()