# GeoFarmX Development Guide

## 1. Development Environment

GeoFarmX follows a modular full-stack development architecture.

The development environment consists of:

- Windows operating system
- Visual Studio Code
- Git version control
- React and TypeScript frontend
- Python and FastAPI backend
- PostgreSQL database server
- PostGIS spatial extension

## 2. Backend Development

The backend is organized into separate configuration, API,
schema and testing components.

The Python virtual environment is located at:

backend/.venv/

Start the development server from the backend directory:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

## 3. Frontend Development

The frontend uses React, TypeScript and Vite.

The frontend architecture separates:

- User interface components
- Environment configuration
- API response interfaces
- HTTP communication services
- Custom React hooks
- Styling and visual assets

Start the frontend from the frontend directory:

```powershell
npm run dev
```

## 4. Development Ports

| Component | Host | Port |
|---|---|---|
| Frontend | localhost | 5173 |
| Backend | 127.0.0.1 | 8000 |
| PostgreSQL | localhost | 5432 |

## 5. Environment Configuration

Backend configuration:

backend/.env

Frontend configuration:

frontend/.env

Example configurations:

backend/.env.example

frontend/.env.example

Actual environment files must remain excluded from Git.

## 6. Database Infrastructure

Verified local infrastructure:

- PostgreSQL 19.0
- PostGIS 3.7.0
- GEOS 3.15.1
- PROJ 9.8.1

Database connectivity and spatial geometry operations were
successfully verified.

The dedicated GeoFarmX database and backend database connection
will be implemented in the next development step.

## 7. Development Workflow

1. Select the current development task.
2. Create or modify the required files.
3. Verify application functionality.
4. Run relevant automated tests.
5. Record implementation results.
6. Review changed files.
7. Commit the verified implementation to Git.
8. Continue to the next development task.

## 8. Coding Standards

- Use meaningful variable and function names.
- Maintain separation of responsibilities.
- Avoid duplicated configuration.
- Use typed interfaces and validated API schemas.
- Handle exceptions and unavailable services appropriately.
- Do not expose confidential credentials.
- Preserve data provenance and measurement units.
- Do not fabricate agricultural observations.
- Document significant technical decisions.

## 9. Future Development

Additional packages and infrastructure will be introduced
only when justified by functional requirements.

External agricultural data services must be verified for
availability, access requirements, licensing and data limitations.