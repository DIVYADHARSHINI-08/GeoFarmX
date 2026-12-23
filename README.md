# GeoFarmX

## A Multilingual AI-powered Geospatial Intelligence Platform for Precision Agriculture

GeoFarmX is a final-year engineering project designed to integrate
geospatial, environmental, agricultural and artificial intelligence
technologies into a unified farm-centred decision-support platform.

## Institution

Saveetha Engineering College
Chennai, Tamil Nadu, India

## Project Team

- Divya Dharshini R — Computer Science and Engineering
- Ezhil Sree J — Artificial Intelligence and Data Science

## Project Objectives

- Develop a farm-boundary-centred agricultural intelligence platform.
- Integrate heterogeneous global and regional environmental datasets.
- Maintain data provenance, quality metadata and uncertainty information.
- Construct a persistent Unified Farm Profile.
- Develop interpretable agricultural decision-support services.
- Provide evidence-grounded conversational assistance.
- Evaluate spatial correctness, data quality and system performance.

## Proposed Functional Modules

1. User and Farm Management
2. GIS-Based Field Mapping
3. Satellite Imagery and NDVI Monitoring
4. Weather Data Integration
5. Soil Intelligence
6. Crop Suitability Prediction
7. Crop Health Assessment
8. AI-Based Decision Support
9. GeoFarm Copilot
10. Agricultural Alerts and Recommendations

## Technology Stack

### Frontend

- React
- TypeScript
- Vite
- CSS
- Lucide React

### Backend

- Python
- FastAPI
- Pydantic
- Pydantic Settings
- Uvicorn

### Database Infrastructure

- PostgreSQL 19
- PostGIS 3.7

### Planned Technologies

- SQLAlchemy
- GeoAlchemy2
- Alembic
- Leaflet
- Recharts
- GeoPandas
- Rasterio
- Scikit-learn
- Explainable AI
- Retrieval-Augmented Generation

Planned technologies will be introduced when required by the relevant
development modules.

## Current Implementation Status

The GeoFarmX precision agriculture platform is under active development.

Implemented and validated capabilities include:

- Authentication, user management and farm registration.
- GIS-based field mapping and versioned geographical boundaries.
- Location and environmental data source intelligence.
- Weather, soil, terrain, satellite and hydrological intelligence.
- Historical climate data acquisition and vegetation monitoring.
- FAO GAEZ regional agricultural intelligence.
- Persistent and versioned Unified Farm Profiles.
- GeoDecision evidence-readiness assessments.
- Crop scientific reference analysis, APIs and dashboard.
- Annual, monthly and seasonal climate analytics, APIs and dashboard.
- Historical rainfall and consolidated water intelligence.
- Water analytical persistence and read-only APIs.
- Scientific evidence traceability and report integrity verification.
- Backend and frontend automated regression testing.

## Repository Structure

- frontend/ — React application
- backend/ — FastAPI application and tests
- docs/ — Technical documentation
- README.md — Project overview

## Development Prerequisites

- Git
- VS Code
- Node.js and npm
- Python
- PostgreSQL
- PostGIS

## Backend Setup

Open PowerShell from the repository root.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If the virtual environment already exists, reuse it.

Create a local environment configuration from the example:

```powershell
Copy-Item .env.example .env
```

Do not overwrite an existing configured .env file.

Start the backend:

```powershell
python -m uvicorn app.main:app --reload
```

## Frontend Setup

Open a separate PowerShell terminal from the repository root.

```powershell
cd frontend
npm ci
```

Create a local frontend environment configuration:

```powershell
Copy-Item .env.example .env
```

Do not overwrite an existing configured .env file.

Start the frontend:

```powershell
npm run dev
```

## Development URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend | http://127.0.0.1:8000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |

## Available API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | / | Application information |
| GET | /api/v1/system/health | Backend health |
| GET | /api/v1/system/info | Project information |

## Testing

Backend testing:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```

Frontend verification:

```powershell
cd frontend
npm run lint
npm run build
```

Run these command groups in separate terminals starting from the
repository root.

## Technical Documentation

- [Development Guide](docs/DEVELOPMENT.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Testing Records](docs/TESTING.md)
- [Project Progress](docs/PROJECT_PROGRESS.md)

## Security

- Private environment files must not be committed.
- Database passwords and private API keys must remain backend-only.
- Example configuration files must not contain actual credentials.
- Farm-location information must be handled responsibly.

## Responsible Agricultural Intelligence

GeoFarmX is designed as an advisory decision-support system.

Satellite-derived indicators, gridded environmental estimates,
field measurements and model predictions must remain distinguishable.

Missing agricultural information must not be fabricated.

Recommendations should communicate supporting evidence, limitations
and relevant uncertainty.

## Project Status

Under active development - December 2026.

Completed analytical foundations:

- GeoDecision readiness intelligence.
- Crop scientific reference intelligence.
- Historical climate intelligence.
- Water analytical backend and retrieval APIs.

Next development milestones:

- Water report generation API and frontend dashboard.
- Crop health and environmental risk analytics.
- Multilingual GeoFarm Copilot using grounded agricultural evidence.
- Predictive machine learning with appropriate scientific validation.
- Agricultural alerts, recommendations and field evaluation.

The system does not currently claim demonstrated improvements in
crop yield, irrigation efficiency or predictive accuracy.

## Database Infrastructure

GeoFarmX uses PostgreSQL with PostGIS for persistent
geospatial data management.

### Database Technologies

- PostgreSQL 19.0
- PostGIS 3.7.0
- SQLAlchemy 2.x
- Psycopg 3
- GeoAlchemy2
- Alembic

### Implemented Infrastructure

- Restricted application database account
- Environment-based database configuration
- Spatial data storage verification
- Geometry validation and area calculation tests
- SQLAlchemy connection pooling
- Database session and transaction management
- FastAPI dependency injection
- Application lifecycle resource cleanup
- Live PostgreSQL and PostGIS health API
- React database infrastructure monitoring

### Database Verification

Run from the backend directory:

python -m app.db.connection

Database health endpoint:

http://127.0.0.1:8000/api/v1/system/database

### Current Limitations

- Environmental evidence coverage varies by location.
- Model estimates do not replace direct field measurements.
- Predictive ML and multilingual conversational services remain under development.
- Production deployment and field-level validation remain pending.
