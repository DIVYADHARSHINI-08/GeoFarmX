# GeoFarmX System Architecture

## 1. Architecture Overview

GeoFarmX is designed as a modular geospatial agricultural
decision-support platform.

The architecture separates user interaction, source acquisition,
geospatial processing, analytical services and presentation.

## 2. Proposed Logical Layers

### Layer 1 — User and Farm Interaction

- User authentication
- Farm registration
- Interactive GIS mapping
- Farm management
- User dashboard

### Layer 2 — Source Registry and Data Acquisition

- Location Intelligence Engine
- Global data-source registry
- Country-specific source registry
- Satellite data
- Weather and climate data
- Soil and terrain data
- Hydrological information
- Agricultural knowledge sources

### Layer 3 — Geospatial Processing and Data Fusion

- Geometry validation
- Coordinate reference system transformation
- Spatial data extraction
- Temporal alignment
- Measurement unit normalization
- Feature generation
- Data-quality assessment
- Provenance management
- Unified Farm Profile

### Layer 4 — Analytical Decision Services

- Crop Intelligence
- Water Intelligence
- Climate Intelligence
- Risk Intelligence
- Rule-based analytical methods
- Machine-learning models
- Explainable AI

### Layer 5 — Presentation and Conversational Assistance

- Interactive dashboards
- Environmental visualizations
- Agricultural recommendations
- Alerts
- Evidence-grounded GeoFarm Copilot

These layers represent the proposed complete architecture.
They are not all implemented at the current development stage.

## 3. Current Implemented Architecture

```mermaid
flowchart TD
    A[React Frontend] --> B[System Status Component]
    B --> C[Custom React Hook]
    C --> D[System API Service]
    D --> E[Centralized API Client]
    E -->|HTTP REST JSON| F[FastAPI Backend]
    F --> G[System Health Endpoint]
    F --> H[Application Information Endpoint]
```

## 4. Database Infrastructure

PostgreSQL and PostGIS have been installed and verified
independently of the application.

The planned database integration is:

```mermaid
flowchart TD
    A[FastAPI Backend] --> B[SQLAlchemy]
    B --> C[PostgreSQL]
    C --> D[PostGIS]
    C --> E[Application Records]
    D --> F[Spatial Farm Geometry]
```

This database connection is planned and has not yet
been implemented.

## 5. Core Architectural Principles

- Modular design
- Versioned REST API
- Centralized environment configuration
- Spatially aware data representation
- Explicit evidence types
- Traceable data provenance
- Explainable analytical outputs
- Responsible AI
- Human oversight

## 6. Data Integrity Requirements

The system must distinguish between:

- Direct field measurements
- Satellite-derived estimates
- Gridded model products
- Reanalysis products
- Administrative records
- User-entered information
- Derived indicators
- Model predictions

Missing data must be explicitly represented.

Spatial resampling must not be presented as an improvement
in measurement accuracy.

## 7. Current Limitations

- Application database connectivity is pending.
- Authentication and authorization are pending.
- Agricultural data integrations are pending.
- Machine-learning datasets and labels are not finalized.
- No analytical performance results are available.
- No field trials or user evaluations have been completed.

## Implemented Database Infrastructure

The GeoFarmX backend uses SQLAlchemy 2.0 with Psycopg 3
to communicate with PostgreSQL and PostGIS.

Database Infrastructure Components:

- app/core/config.py
  Environment configuration and credential management.

- app/db/base.py
  Declarative model foundation.

- app/db/session.py
  Database engine, connection pooling and sessions.

- app/db/connection.py
  Direct database connectivity verification.

- app/db/health.py
  PostgreSQL and PostGIS readiness verification.

- app/api/dependencies.py
  Centralized FastAPI database dependency.

- app/core/lifespan.py
  Application lifecycle resource management.

- app/schemas/database.py
  Database health response validation.

The database readiness endpoint exposes operational status
without revealing database credentials or server versions.

The React frontend retrieves readiness information through
the REST API and displays database infrastructure status.

Permanent database models and migration scripts will
be introduced during database architecture development.

## Backend Service and Repository Architecture

GeoFarmX follows a layered backend architecture
to separate HTTP communication, business logic,
data access and database persistence.

### Repository Layer

Repositories encapsulate SQLAlchemy queries and
database persistence operations.

Repository responsibilities include:

- Entity retrieval.
- Query construction.
- Data persistence operations.
- Reusable database access.

Repositories receive existing database sessions
and do not independently manage session lifecycles
or commit application transactions.

### Service Layer

Services encapsulate application-level business
logic and coordinate repository operations.

Service responsibilities include:

- Business rule enforcement.
- Input normalization.
- Application workflow coordination.
- Domain-level error handling.

### Initial Implementation

The RoleRepository and RoleService establish
the reference architecture for future user,
authentication, farm, GIS and analytical services.

## Authentication Security Architecture

GeoFarmX uses Argon2id for password hashing
and signed JWT access tokens for authentication.

Security components include:

- Argon2id password hashing with random salts.
- Password verification utilities.
- Password length validation.
- Environment-based authentication configuration.
- JWT signature, issuer and audience verification.
- JWT expiration and token-use validation.
- Typed user and session identifiers.
- SHA-256 session token fingerprinting.

Authentication secrets are stored outside version
control using environment variables.

Access tokens contain identity and session references
rather than confidential agricultural information.

Database-backed session verification, revocation,
login throttling and authorization will be implemented
in subsequent authentication tasks.

## User Registration Workflow

The public registration endpoint validates user
information and assigns the farmer role internally.

The authentication service coordinates the user
repository, password hashing utilities and role
management service.

Duplicate emails are prevented through database-level
unique constraints and conflict handling.

The registration response excludes passwords,
password hashes and authentication secrets.

## Database-Backed Authentication Sessions

GeoFarmX uses signed JWT access tokens combined
with persistent PostgreSQL authentication sessions.

Each access token references a user identifier,
a session identifier and a unique token identifier.

The authentication service verifies the token,
session ownership, stored token fingerprint,
session expiration, revocation status and
user account activation status.

Raw access tokens are not stored in PostgreSQL.

Logout revokes the corresponding session, preventing
subsequent authenticated requests using that token.

The initial access token lifetime is 30 minutes.
Refresh token rotation is not yet implemented.

## Role-Based Authorization

GeoFarmX implements role-based access control
using database-backed application roles.

Initial roles:

- Farmer
- Administrator

Protected API requests validate the access token,
authentication session, active user account and
current application role.

Reusable FastAPI dependencies enforce access
requirements without duplicating authorization logic.

Public registration assigns the farmer role only.

Administrator privileges cannot be assigned through
public registration or client-supplied request fields.

Farm ownership and resource-level authorization
will be implemented in farm management services.

## Farm Management Architecture

GeoFarmX provides authenticated farm management
through a dedicated repository, service and API layer.

Farm ownership is determined using the authenticated
user identifier and is never accepted directly from
the public request body.

Farm queries are scoped by both owner identifier
and farm identifier.

Farm deactivation uses a soft-delete strategy to
preserve historical agricultural records.

List operations support pagination and return
active farms belonging to the authenticated user.

Field management and spatial boundary registration
will extend this farm management architecture.

## Agricultural Field Management

GeoFarmX supports multiple agricultural fields
within each registered farm.

Agricultural field access is scoped by:

- Authenticated user identifier.
- Parent farm identifier.
- Field identifier.
- Active parent farm status.
- Active field status.

Write operations lock the parent farm before
performing field modifications.

Soft deactivation preserves historical agricultural
and geospatial records.

Spatial boundary registration is implemented
separately from basic field metadata management.

## Geospatial Boundary Processing

GeoFarmX accepts two-dimensional agricultural
field boundaries using GeoJSON Polygon and
MultiPolygon geometry types.

All geometry is normalized to MultiPolygon
with EPSG:4326 before database storage.

PostGIS validates polygon topology and provides
geography-based area calculations.

Boundary versions preserve historical geometries
for traceable environmental observations and
analytical results.

Spatial write operations lock the parent farm
and agricultural field before allocating
a new boundary version.

Current Limitations:

- Antimeridian-crossing boundaries are unsupported.
- Polar boundary geometries are unsupported.
- Input boundaries are limited to 10,000 positions.
- Survey-grade boundary accuracy is not established.
- Real agricultural field validation remains pending.
- Production request-size limits remain pending.

## Location Intelligence Engine

The Location Intelligence Engine derives spatial
context from versioned agricultural field boundaries.

Calculated outputs include:

- Geographic centroid.
- Interior representative point.
- Spatial bounding box.
- Geographic coordinate reference system.
- Field area.
- Boundary version identifier.

Administrative region identification uses explicit
polygon coverage checks against a locally configured
GeoJSON administrative dataset.

Administrative responses preserve source metadata
and distinguish resolved, unresolved, ambiguous
and unconfigured location states.

Synthetic administrative data is blocked by default.

Real administrative dataset selection, licensing
verification and scalable spatial indexing will
be addressed during the data source integration stage.

## Functional Backend Milestone

The GeoFarmX functional backend provides an integrated
application foundation for agricultural intelligence.

Implemented capabilities:

- User registration and authentication.
- Argon2id password security.
- Database-backed JWT sessions.
- Role-based authorization.
- Farm and agricultural field management.
- Resource-level ownership validation.
- GeoJSON boundary registration.
- PostGIS spatial calculations.
- Historical boundary versioning.
- Location intelligence.

The backend exposes twenty functional API operations,
excluding foundation and system monitoring endpoints.