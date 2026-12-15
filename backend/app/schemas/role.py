"""
GeoFarmX application role response schemas.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RoleResponse(BaseModel):
    """Public representation of an application role."""

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    code: str

    name: str