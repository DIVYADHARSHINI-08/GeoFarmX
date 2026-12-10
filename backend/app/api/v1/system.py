"""
GeoFarmX System Information and Health Endpoints.
"""

from datetime import datetime, timezone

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