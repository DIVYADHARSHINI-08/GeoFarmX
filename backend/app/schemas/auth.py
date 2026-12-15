"""
GeoFarmX authentication request and response schemas.
"""

from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)
from datetime import datetime
from typing import Literal
from app.core.security import validate_password


class UserRegistrationRequest(BaseModel):
    """Public user registration request."""

    model_config = ConfigDict(
        extra="forbid",
    )

    full_name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr = Field(
        max_length=254,
    )

    password: SecretStr

    @field_validator(
        "full_name",
        mode="before",
    )
    @classmethod
    def normalize_name(cls, value):

        if isinstance(value, str):
            return value.strip()

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(
        cls,
        value: str,
    ) -> str:

        return value.lower()

    @field_validator("password")
    @classmethod
    def check_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        validate_password(
            value.get_secret_value()
        )

        return value


class UserRegistrationResponse(BaseModel):
    """Safe public registration response."""

    id: UUID

    full_name: str

    email: EmailStr

    role: str

    is_active: bool

class UserLoginRequest(BaseModel):
    """User authentication request."""

    model_config = ConfigDict(
        extra="forbid",
    )

    email: EmailStr = Field(
        max_length=254,
    )

    password: SecretStr

    @field_validator("email")
    @classmethod
    def normalize_login_email(
        cls,
        value: str,
    ) -> str:

        return value.lower()

    @field_validator("password")
    @classmethod
    def validate_login_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        password = value.get_secret_value()

        if not 1 <= len(password) <= 128:

            raise ValueError(
                "Invalid password length."
            )

        return value


class UserLoginResponse(BaseModel):
    """Successful authentication response."""

    access_token: str

    token_type: Literal["bearer"] = "bearer"

    expires_at: datetime

    user: UserRegistrationResponse
