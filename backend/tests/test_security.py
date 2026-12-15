"""
Unit tests for GeoFarmX authentication configuration
and security utilities.
"""

from datetime import datetime, timedelta, timezone

from uuid import uuid4

import jwt
import pytest

from pydantic import ValidationError

from app.core.auth_config import AuthSettings

from app.core.security import (
    JWT_ALGORITHM,
    InvalidAccessTokenError,
    validate_password,
    hash_password,
    verify_password,
    password_needs_rehash,
    create_access_token,
    decode_access_token,
    hash_session_token,
)


TEST_PASSWORD = "Synthetic Test Password 2026"


@pytest.fixture
def auth_settings():
    """Provide isolated synthetic authentication settings."""

    return AuthSettings(
        secret_key="a" * 64,
        access_token_minutes=30,
        issuer="GeoFarmX-Test",
        audience="GeoFarmX-Test-API",
        _env_file=None,
    )


def test_authentication_configuration(auth_settings):

    assert auth_settings.access_token_minutes == 30

    assert auth_settings.issuer == "GeoFarmX-Test"

    assert auth_settings.audience == "GeoFarmX-Test-API"


def test_invalid_secret_rejected():

    with pytest.raises(ValidationError):

        AuthSettings(
            secret_key="invalid",
            _env_file=None,
        )


def test_invalid_token_expiry_rejected():

    with pytest.raises(ValidationError):

        AuthSettings(
            secret_key="a" * 64,
            access_token_minutes=120,
            _env_file=None,
        )


def test_password_validation():

    validate_password(TEST_PASSWORD)


def test_short_password_rejected():

    with pytest.raises(ValueError):

        validate_password("short")


def test_long_password_rejected():

    with pytest.raises(ValueError):

        validate_password("a" * 129)


def test_password_hashing():

    password_hash = hash_password(TEST_PASSWORD)

    assert password_hash != TEST_PASSWORD

    assert password_hash.startswith("$argon2id$")


def test_correct_password_verification():

    password_hash = hash_password(TEST_PASSWORD)

    assert verify_password(
        TEST_PASSWORD,
        password_hash,
    ) is True


def test_incorrect_password_verification():

    password_hash = hash_password(TEST_PASSWORD)

    assert verify_password(
        "Incorrect password",
        password_hash,
    ) is False


def test_invalid_password_hash():

    assert verify_password(
        TEST_PASSWORD,
        "invalid-hash",
    ) is False


def test_password_hash_uses_unique_salt():

    first_hash = hash_password(TEST_PASSWORD)

    second_hash = hash_password(TEST_PASSWORD)

    assert first_hash != second_hash

    assert verify_password(
        TEST_PASSWORD,
        first_hash,
    )

    assert verify_password(
        TEST_PASSWORD,
        second_hash,
    )


def test_password_rehash_check():

    password_hash = hash_password(TEST_PASSWORD)

    assert password_needs_rehash(
        password_hash
    ) is False


def test_access_token_creation(auth_settings):

    user_id = uuid4()

    session_id = uuid4()

    access_token = create_access_token(
        user_id=user_id,
        session_id=session_id,
        settings=auth_settings,
    )

    assert access_token.token

    assert access_token.expires_at > datetime.now(
        timezone.utc
    )


def test_access_token_validation(auth_settings):

    user_id = uuid4()

    session_id = uuid4()

    access_token = create_access_token(
        user_id=user_id,
        session_id=session_id,
        settings=auth_settings,
    )

    claims = decode_access_token(
        access_token.token,
        settings=auth_settings,
    )

    assert claims.user_id == user_id

    assert claims.session_id == session_id

    assert claims.token_id is not None

    assert claims.expires_at == access_token.expires_at


def test_invalid_access_token(auth_settings):

    with pytest.raises(InvalidAccessTokenError):

        decode_access_token(
            "invalid-token",
            settings=auth_settings,
        )


def test_expired_access_token(auth_settings):

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(uuid4()),
        "sid": str(uuid4()),
        "jti": str(uuid4()),
        "iss": auth_settings.issuer,
        "aud": auth_settings.audience,
        "iat": now - timedelta(hours=1),
        "nbf": now - timedelta(hours=1),
        "exp": now - timedelta(minutes=1),
        "token_use": "access",
    }

    token = jwt.encode(
        payload,
        bytes.fromhex(
            auth_settings.secret_key.get_secret_value()
        ),
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(InvalidAccessTokenError):

        decode_access_token(
            token,
            settings=auth_settings,
        )


def test_incorrect_token_signature(auth_settings):

    access_token = create_access_token(
        user_id=uuid4(),
        session_id=uuid4(),
        settings=auth_settings,
    )

    incorrect_settings = AuthSettings(
        secret_key="b" * 64,
        issuer=auth_settings.issuer,
        audience=auth_settings.audience,
        access_token_minutes=30,
        _env_file=None,
    )

    with pytest.raises(InvalidAccessTokenError):

        decode_access_token(
            access_token.token,
            settings=incorrect_settings,
        )


def test_incorrect_token_audience(auth_settings):

    access_token = create_access_token(
        user_id=uuid4(),
        session_id=uuid4(),
        settings=auth_settings,
    )

    incorrect_settings = AuthSettings(
        secret_key="a" * 64,
        issuer=auth_settings.issuer,
        audience="Different-Application",
        access_token_minutes=30,
        _env_file=None,
    )

    with pytest.raises(InvalidAccessTokenError):

        decode_access_token(
            access_token.token,
            settings=incorrect_settings,
        )


def test_session_token_hash():

    token = "synthetic-session-token"

    token_hash = hash_session_token(token)

    assert token_hash != token

    assert len(token_hash) == 64

    assert token_hash == hash_session_token(token)


def test_different_session_tokens():

    first_hash = hash_session_token("first-token")

    second_hash = hash_session_token("second-token")

    assert first_hash != second_hash