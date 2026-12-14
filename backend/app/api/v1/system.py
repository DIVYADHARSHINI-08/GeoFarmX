"""
GeoFarmX System Information and Health Endpoints.
"""

from datetime import datetime, timezone
from fastapi import Response

from app.db.health import check_database_health
from app.schemas.database import DatabaseHealthResponse
from fastapi import APIRouter

from app.core.config import settings
from app.schemas.system import (
    HealthResponse,
    ApplicationInfoResponse,
)


router = APIRouter(
    prefix="/system",
    tags=["System"],
)


@router.get(
    "/health",
    response_model=HealthResponse,
)
def health_check():
    """Check whether the GeoFarmX API is operational."""

    return HealthResponse(
        status="healthy",
        application=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/info",
    response_model=ApplicationInfoResponse,
)
def application_info():
    """Return GeoFarmX project information."""

    return ApplicationInfoResponse(
        name=settings.app_name,
        version=settings.app_version,
        description=(
            "An AI-Driven Geospatial Decision Support "
            "Platform for Precision Agriculture"
        ),
        institution=(
            "Saveetha Engineering College, "
            "Chennai, Tamil Nadu, India"
        ),
        project_type="Final Year Engineering Project",
        academic_phase="Phase 1",
        development_status="Under Development",
        planned_modules=[
            "User and Farm Management",
            "GIS-Based Field Mapping",
            "Satellite Imagery and NDVI Monitoring",
            "Weather Data Integration",
            "Soil Intelligence",
            "Crop Suitability Prediction",
            "Crop Health Assessment",
            "AI-Based Decision Support",
            "GeoFarm Copilot",
            "Agricultural Alerts and Recommendations",
        ],
    )

@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    responses={
        503: {
            "model": DatabaseHealthResponse,
            "description": "Database infrastructure unavailable",
        }
    },
)
def get_database_health(
    response: Response,
) -> DatabaseHealthResponse:
    """Return live database readiness information."""

    health = check_database_health()

    response.headers["Cache-Control"] = "no-store"

    if health.status != "healthy":
        response.status_code = 503

    return health