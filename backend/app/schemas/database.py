"""
Database health response schemas for GeoFarmX.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DatabaseHealthResponse(BaseModel):
    """Public database readiness information."""

    status: Literal["healthy", "unavailable"]

    database: Literal[
        "connected",
        "unavailable",
    ]

    postgis: Literal[
        "available",
        "unavailable",
        "unknown",
    ]

    checked_at: datetime