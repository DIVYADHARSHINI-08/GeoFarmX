
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router


# ==========================================
# GeoFarmX Application Configuration
# ==========================================

app = FastAPI(
    title="GeoFarmX API",
    description=(
        "GeoFarmX is an AI-driven geospatial agricultural "
        "intelligence and decision-support platform."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)


# ==========================================
# CORS Configuration
# ==========================================

allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# Register API Version 1
# ==========================================

app.include_router(api_router)


# ==========================================
# Root Endpoint
# ==========================================

@app.get("/", tags=["Root"])
async def root():
    """
    Return the backend welcome response.
    """

    return {
        "message": "Welcome to GeoFarmX API",
        "application": "GeoFarmX",
        "version": "0.1.0",
        "documentation": "/docs",
        "health_check": "/api/v1/system/health",
        "application_info": "/api/v1/system/info",
    }
