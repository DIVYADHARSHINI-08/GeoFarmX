
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """
    Response schema for the backend health-check API.
    """

    status: Literal["healthy"]
    application: str
    version: str
    timestamp: datetime


class ApplicationInfoResponse(BaseModel):
    """
    Response schema containing GeoFarmX project information.
    """

    name: str
    version: str
    description: str
    institution: str
    project_type: str
    academic_phase: str
    development_status: str
    planned_modules: list[str]
