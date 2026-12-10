
from datetime import datetime, timezone

from fastapi import APIRouter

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
    summary="Check GeoFarmX backend health",
)
async def health_check():
    """
    Verify that the GeoFarmX API server
    is running and responding.
    """

    return HealthResponse(
        status="healthy",
        application="GeoFarmX",
        version="0.1.0",
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/info",
    response_model=ApplicationInfoResponse,
    summary="Get GeoFarmX application information",
)
async def application_info():
    """
    Return project metadata and planned
    functional modules.
    """

    return ApplicationInfoResponse(
        name="GeoFarmX",
        version="0.1.0",
        description=(
            "An AI-Driven Geospatial Decision Support "
            "Platform for Precision Agriculture"
        ),
        institution="Saveetha Engineering College",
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
