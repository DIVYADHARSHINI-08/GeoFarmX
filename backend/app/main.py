"""
GeoFarmX FastAPI Application Entry Point.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.lifespan import lifespan
from app.api.v1.router import api_router
from app.core.config import settings
from app.api.v1.auth import router as auth_router
from app.api.v1.admin import router as admin_router
from app.api.v1.farms import router as farm_router
from app.api.v1.fields import router as field_router
from app.api.v1.boundaries import router as boundary_router
from app.api.v1.locations import router as location_router


app = FastAPI(
    title=f"{settings.app_name} API",
    description=(
        "An AI-driven geospatial decision support "
        "platform for precision agriculture."
    ),
    version=settings.app_version,
    docs_url="/docs",
    lifespan=lifespan,
    redoc_url="/redoc",
)


# Configure Cross-Origin Resource Sharing
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register application API routes
app.include_router(api_router)


@app.get("/", tags=["Root"])
def root():
    """Return basic application information."""

    return {
        "message": "Welcome to GeoFarmX API",
        "application": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_environment,
        "documentation": "/docs",
        "health": "/api/v1/system/health",
        "info": "/api/v1/system/info",
    }

app.include_router(
    auth_router,
    prefix="/api/v1",
)

app.include_router(
    admin_router,
    prefix="/api/v1",
)

app.include_router(
    farm_router,
    prefix="/api/v1",
)

app.include_router(
    field_router,
    prefix="/api/v1",
)

app.include_router(
    boundary_router,
    prefix="/api/v1",
)

app.include_router(
    location_router,
    prefix="/api/v1",
)