
from fastapi import APIRouter

from app.api.v1.system import router as system_router


api_router = APIRouter(
    prefix="/api/v1"
)


# System endpoints

api_router.include_router(system_router)


# Additional GeoFarmX routers will
# be registered here as development progresses.
#
# Authentication
# User Management
# Farm Management
# GIS and Location Intelligence
# Weather Intelligence
# Satellite Monitoring
# Soil Intelligence
# Crop Intelligence
# Water Intelligence
# Risk Intelligence
# GeoFarm Copilot
# Agricultural Alerts
