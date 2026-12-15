"""
GeoFarmX agricultural field request and response schemas.
"""

from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)


FieldName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]


FieldDescription = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        max_length=1000,
    ),
]


class FieldCreate(BaseModel):
    """Request schema for creating an agricultural field."""

    model_config = ConfigDict(
        extra="forbid",
    )

    name: FieldName

    description: FieldDescription | None = None


class FieldUpdate(BaseModel):
    """Request schema for partially updating a field."""

    model_config = ConfigDict(
        extra="forbid",
    )

    name: FieldName | None = None

    description: FieldDescription | None = None

    @model_validator(mode="after")
    def validate_update(self):

        if not self.model_fields_set:

            raise ValueError(
                "At least one field must be provided."
            )

        if (
            "name" in self.model_fields_set
            and self.name is None
        ):

            raise ValueError(
                "Field name cannot be null."
            )

        return self


class FieldResponse(BaseModel):
    """Public representation of an agricultural field."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    farm_id: UUID

    name: str

    description: str | None

    is_active: bool