"""
GeoFarmX farm management request and response schemas.
"""

from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)


FarmName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]


FarmDescription = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        max_length=1000,
    ),
]


class FarmCreate(BaseModel):
    """Request schema for creating a farm."""

    model_config = ConfigDict(
        extra="forbid",
    )

    name: FarmName

    description: FarmDescription | None = None


class FarmUpdate(BaseModel):
    """Request schema for partially updating a farm."""

    model_config = ConfigDict(
        extra="forbid",
    )

    name: FarmName | None = None

    description: FarmDescription | None = None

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
                "Farm name cannot be null."
            )

        return self


class FarmResponse(BaseModel):
    """Public representation of a farm."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    owner_id: UUID

    name: str

    description: str | None

    is_active: bool