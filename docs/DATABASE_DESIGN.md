# GeoFarmX Database Architecture and Design

## 1. Purpose

GeoFarmX uses a farm-centred geospatial database architecture
to support agricultural data integration, spatial processing,
environmental analysis and explainable decision support.

## 2. Database Technologies

- PostgreSQL
- PostGIS
- SQLAlchemy 2.0
- GeoAlchemy2
- Psycopg 3
- Alembic

## 3. Database Design Standards

- UUID primary keys and foreign keys.
- Plural snake_case table names.
- Snake_case column names.
- Time-zone-aware timestamp storage.
- WGS 84 geographic coordinate system (EPSG:4326).
- MultiPolygon agricultural field geometry.
- Geography-based area calculation.
- Area stored in square metres.
- GiST spatial indexing.
- Secure password hashing.
- Ownership-based farm access control.
- Versioned field boundaries.
- Explicit data provenance and quality metadata.
- Missing measurements represented as NULL.
- Alembic-managed database schema migrations.

## 4. Core Application Entities

| Entity | Purpose |
|--------|---------|
| roles | Platform authorization roles |
| users | Registered user accounts |
| auth_sessions | Authentication session management |
| farms | Farm management units |
| fields | Agricultural field identities |
| field_boundaries | Versioned spatial boundaries |
| crops | Crop definitions |
| crop_seasons | Field-specific crop cultivation records |
| farm_management_records | Agricultural management activities |
| field_contexts | Regional and geographic context |

## 5. Environmental Data Entities

| Entity | Purpose |
|--------|---------|
| data_providers | Data publishing organizations |
| datasets | Source Registry definitions |
| dataset_versions | Versioned dataset metadata |
| data_sync_jobs | Acquisition and processing history |
| observations | Environmental observation metadata |
| observation_values | Measurements, indicators and units |
| farm_profiles | Versioned Unified Farm Profiles |
| profile_observations | Observation and profile associations |

## 6. Decision Intelligence Entities

| Entity | Purpose |
|--------|---------|
| model_versions | Analytical and ML model metadata |
| analysis_runs | Analytical execution and results |
| recommendations | Evidence-based agricultural guidance |
| alerts | Agricultural and data-quality alerts |

## 7. GeoFarm Copilot Entities

| Entity | Purpose |
|--------|---------|
| knowledge_documents | Verified agricultural publications |
| knowledge_chunks | Searchable document fragments |
| conversations | Assistant conversation sessions |
| messages | Conversation messages |
| message_citations | Supporting evidence references |

## 8. Core Entity Relationship Diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    USERS ||--o{ FARMS : owns
    FARMS ||--o{ FIELDS : contains
    FIELDS ||--o{ FIELD_BOUNDARIES : versions
    FIELDS ||--o{ CROP_SEASONS : cultivates
    CROPS ||--o{ CROP_SEASONS : identifies
    FIELD_BOUNDARIES ||--o{ FIELD_CONTEXTS : contextualizes
    FIELD_BOUNDARIES ||--o{ OBSERVATIONS : references
    FIELD_BOUNDARIES ||--o{ FARM_PROFILES : summarizes
    FARM_PROFILES ||--o{ ANALYSIS_RUNS : supports
    ANALYSIS_RUNS ||--o{ RECOMMENDATIONS : generates
    FIELDS ||--o{ ALERTS : receives
```

## 9. Data Provenance Relationships

```mermaid
erDiagram
    DATA_PROVIDERS ||--o{ DATASETS : publishes
    DATASETS ||--o{ DATASET_VERSIONS : versions
    DATASET_VERSIONS ||--o{ DATA_SYNC_JOBS : acquired_by
    FIELD_BOUNDARIES ||--o{ DATA_SYNC_JOBS : targets
    DATA_SYNC_JOBS ||--o{ OBSERVATIONS : produces
    FIELD_BOUNDARIES ||--o{ OBSERVATIONS : contextualizes
    DATASET_VERSIONS ||--o{ OBSERVATIONS : originates
    OBSERVATIONS ||--o{ OBSERVATION_VALUES : contains
    OBSERVATIONS ||--o{ PROFILE_OBSERVATIONS : contributes
    FARM_PROFILES ||--o{ PROFILE_OBSERVATIONS : includes
```

These relationships describe the external dataset acquisition
workflow. User-provided observations may have different origin
records instead of an external dataset version.

## 10. Spatial Data Management

Agricultural fields are represented using versioned
MultiPolygon geometries in EPSG:4326.

Boundary revisions are retained to preserve the relationship
between historical observations and the geometry used
during their acquisition and processing.

A field must have one current boundary after registration.

Geometry validity, non-empty geometry, coordinate ranges,
positive field area and boundary ownership must be verified.

## 11. Data Provenance Requirements

Environmental observations should preserve:

- Source identification.
- Dataset version.
- Field boundary version.
- Observation and acquisition timestamps.
- Processing timestamp.
- Spatial and temporal resolution.
- Units.
- Coordinate reference system.
- Quality indicators.
- Measurement or estimate classification.
- Missing-data status.
- Licence and attribution.
- Processing methodology.

## 12. Security Requirements

- Passwords must never be stored in plain text.
- User email addresses must be normalized and unique.
- Public users cannot assign administrative privileges.
- Farm data access must be authorized.
- Database credentials must remain private.
- Sensitive information must not appear in public APIs.
- Data retention and deletion policies must be established.

## 13. Implementation Strategy

Database models will be developed incrementally.

Permanent database tables will be created through
reviewed Alembic migrations rather than undocumented
manual SQL changes.

The initial implementation prioritizes user management,
farm registration and spatial field storage.

## 14. Design Status

Status: Initial logical architecture proposed.

The physical schema, ORM mappings, migrations and
database constraints have not yet been implemented.

Entity fields, relationships and indexes will be refined
during the corresponding module implementation tasks.

## ORM Model Conventions

GeoFarmX uses SQLAlchemy declarative ORM models with
shared metadata and standardized constraint naming.

### Entity Identifiers

Persistent entities use UUID primary keys to support
independent identifier generation and distributed
data integration.

### Reusable Model Mixins

- UUIDPrimaryKeyMixin: Provides UUID primary keys.
- CreatedAtMixin: Provides creation timestamps.
- TimestampMixin: Provides creation and modification
  timestamps.

### Naming Conventions

- Primary keys: pk_
- Foreign keys: fk_
- Unique constraints: uq_
- Check constraints: ck_
- Indexes: ix_

Database table and column names use snake_case.
Persistent entity table names are generally plural.

### Timestamp Strategy

Timezone-aware PostgreSQL timestamp columns are used
for consistent temporal representation.

API timestamps will be standardized to UTC.

Modification timestamps are maintained through
SQLAlchemy-managed updates.

### Migration Strategy

Permanent database schemas will be managed through
Alembic migration scripts rather than automatic
application startup table creation.

## Identity and Authentication Data Models

GeoFarmX uses a relational identity management
architecture consisting of three core entities.

### Roles

Stores platform-level role identifiers, names
and descriptions.

Each role may be assigned to multiple users.

### Users

Stores unique email identifiers, user profile
information, password hashes, account activation
status and authentication timestamps.

Each user is assigned one primary platform role.

### Authentication Sessions

Stores hashed session credentials, user references,
expiration timestamps and revocation timestamps.

Each user may have multiple authentication sessions.

### Security Design

- Passwords will be hashed using Argon2id.
- Plaintext passwords must never be persisted.
- Session credentials will be stored as digests.
- User email identifiers must be unique and normalized.
- Assigned roles cannot be deleted.
- User deletion cascades to authentication sessions.
- Session expiration and revocation will be
  enforced by the authentication service.

### Database Indexing

Indexes are defined for frequently queried foreign
keys and session expiration timestamps.

Primary and unique constraints provide additional
indexed lookup capabilities.

### Limitations

This task defines the database models only.

Authentication services, role authorization,
email verification, token generation and API
endpoints are pending implementation.

## Farm and Geospatial Field Data Models

The GeoFarmX agricultural entity architecture
consists of three additional persistent models:

- Farm
- Field
- FieldBoundary

### Farm Model

Represents an agricultural property associated
with a registered GeoFarmX user.

A user can manage multiple farms.

### Field Model

Represents an individual agricultural management
unit belonging to a registered farm.

A farm can contain multiple agricultural fields.

### Field Boundary Model

Stores historical versions of agricultural
field geometries.

Spatial geometry configuration:

- Geometry type: MultiPolygon
- Coordinate reference system: WGS 84
- EPSG identifier: 4326
- Coordinate dimensions: 2
- Spatial indexing: GiST
- Spatial database: PostGIS

### Area Calculation

Field area is calculated automatically using
PostGIS geography-based ST_Area calculations.

The canonical area unit is square metres.

Hectares and acres are derived presentation units.

### Boundary Versioning

Each boundary is associated with a field and
a positive revision number.

A composite unique constraint prevents duplicate
revision numbers for the same field.

The latest revision represents the current
boundary under the planned application workflow.

Historical revisions support reproducibility,
data provenance and temporal agricultural analysis.

### Boundary Provenance

Supported boundary acquisition sources:

- drawn
- uploaded
- survey
- imported

### Data Integrity

- Field names are unique within each farm.
- Farm names are unique within each user account.
- Geometry must be valid and non-empty.
- Calculated field area must be positive.
- Referential integrity is enforced.
- Parent deletion is restricted to protect
  historical agricultural information.

### Limitations

- Interactive boundary mapping is not yet implemented.
- Geometry upload and preprocessing are pending.
- Coordinate range validation is pending.
- Revision concurrency handling is pending.
- Historical revision immutability must be
  enforced by the future service layer.
- Permanent schema migrations are pending.

## Agricultural Crop and Season Data Architecture

GeoFarmX incorporates three agricultural models:

- Crop
- GrowingSeason
- CultivationRecord

### Crop Catalog

Maintains standardized crop identifiers,
common names, scientific names, agricultural
classifications and descriptions.

The catalog is independent of individual
farm cultivation records.

### Growing Seasons

Growing seasons are associated with individual
agricultural fields.

Each season has a configurable name, start date
and end date.

This architecture supports regional agricultural
calendars without imposing a fixed national
season classification.

### Cultivation Records

Cultivation records associate crops with
field-specific growing seasons.

Stored information includes:

- Crop identity
- Crop variety
- Cultivation status
- Planned planting date
- Actual planting date
- Expected harvest date
- Actual harvest date
- Reported growth stage
- Growth stage observation date
- Irrigation method

Multiple cultivation records are permitted within
a growing season to support intercropping.

### Data Integrity

- Crop codes must be unique and normalized.
- Growing season ending dates cannot precede
  their starting dates.
- Harvesting dates cannot precede planting dates.
- Active cultivation requires a planting date.
- Harvested cultivation requires a harvest date.
- Irrigation methods use controlled values.
- Referenced growing seasons and crops cannot
  be deleted while cultivation records exist.

### Limitations

- The crop catalog is not yet populated.
- Regional crop calendar datasets are pending.
- Cross-record seasonal date validation is pending.
- Crop growth stage history is pending.
- Intercropped area allocation is pending.
- Yield and crop suitability analysis are pending.
- Permanent database schema migration is pending.

## Data Source Registry and Provenance Architecture

GeoFarmX implements a centralized data source
registry using three relational entities:

- DataSource
- SourceVariable
- DataAcquisition

### Data Source Registry

Maintains dataset identification, provider,
version, geographic scope, spatial resolution,
temporal resolution, access information,
licensing, attribution and verification status.

Registered sources are disabled by default.

Activation requires recorded access availability
and permission for the intended dataset use.

### Source Variables

Each data source may expose multiple variables.

Variable metadata includes:

- Standardized variable code
- Provider-specific variable name
- Native measurement unit
- Canonical measurement unit
- Data kind
- Evidence classification

This structure supports future multi-source
data harmonization and unit normalization.

### Data Acquisition

Acquisition records capture retrieval operations,
execution status, requested temporal periods,
execution timestamps and acquisition parameters.

Field-specific requests may reference a particular
historical field boundary revision.

Source metadata snapshots preserve dataset
identity, version and attribution information.

### Acquisition States

- queued
- running
- succeeded
- failed
- no_data

Successful acquisitions require an asset reference.

Failed acquisitions require an error code.

### Provenance and Security

API credentials, authentication tokens and
signed URLs must never be stored in acquisition
metadata or error messages.

Asset checksums may support evidence integrity
verification.

### Limitations

- External dataset integrations are pending.
- Source coverage is currently descriptive.
- Detailed spatial coverage validation is pending.
- Source selection and ranking are pending.
- Actual licence verification is pending.
- Acquisition transitions and snapshot immutability
  require enforcement by the future service layer.
- PostgreSQL schema migration is pending.

## Decision Support and Recommendation Architecture

GeoFarmX implements five analytical data models:

- AnalysisRun
- DecisionResult
- DecisionEvidence
- Recommendation
- Alert

### Analysis Runs

Records analytical execution history, source
profile, method type, algorithm version,
feature snapshots and execution status.

### Decision Results

Stores analytical categories, normalized scores,
optional crop rankings, explanations, confidence
metadata and documented limitations.

Insufficient-data results cannot contain
normalized scores or rankings.

### Decision Evidence

Links each decision to specific environmental
observations included in its source profile.

Composite foreign keys enforce consistency
between analysis runs, profiles and evidence.

### Recommendations

Stores agricultural advisory outputs, priority,
impact classification and human review status.

High-impact recommendations require review.

Approved and rejected recommendations must
identify a reviewer and review timestamp.

### Alerts

Stores agricultural warnings, severity,
acknowledgement and resolution information.

### Design Limitations

- Analytical algorithms are pending.
- Machine learning model training is pending.
- Confidence calibration is pending.
- Evidence selection validation is pending.
- Recommendation review authorization is pending.
- Alert thresholds and deduplication are pending.
- Notification delivery is pending.
- Permanent PostgreSQL schema migration is pending.

## Alembic Database Migration Architecture

GeoFarmX manages its persistent PostgreSQL
database schema through Alembic migrations.

### Migration Configuration

- Shared SQLAlchemy declarative metadata.
- Automatic persistent model registration.
- Existing application database configuration.
- GeoAlchemy2 spatial migration support.
- PostgreSQL-compatible migration generation.
- Protected spatial extension objects.

### Initial Application Schema

The initial migration defines 20 core
application tables covering:

- Identity and authentication.
- Farm and geospatial field management.
- Agricultural context.
- Data source registry and provenance.
- Environmental observations.
- Unified Farm Profiles.
- Analytical decision support.
- Recommendations and alerts.

### Spatial Database Configuration

- PostGIS MultiPolygon geometry.
- EPSG:4326 coordinate reference system.
- GiST spatial index.
- Geography-based generated area column.

### Migration Safety

- Database backup before migration.
- Review of generated migration scripts.
- Offline SQL preview.
- Migration revision verification.
- Model-to-database table verification.

### Schema Management Policy

Future schema modifications will be implemented
through version-controlled Alembic revisions.

Automatic production table creation through
SQLAlchemy metadata is avoided.

## Database Schema Integration and Verification

The initial GeoFarmX relational and geospatial
database schema has been migrated into PostgreSQL
using Alembic.

The application schema includes entity groups for:

- User and identity management.
- Farm and spatial field management.
- Agricultural and cultivation records.
- Data source registry and acquisition.
- Environmental observations.
- Unified Farm Profiles.
- Analysis and decision intelligence.
- Recommendations and alerts.

Integration tests verified database persistence,
spatial operations, selected relational constraints,
evidence relationships and transaction rollback.

### Technical Decisions

- PostgreSQL is the primary relational database.
- PostGIS provides spatial data management.
- WGS 84 (EPSG:4326) is the geometry storage CRS.
- Geography-based calculations provide field area.
- UUIDs are used for application entity identifiers.
- Alembic manages database schema evolution.
- Synthetic integration data is rollback protected.

### Current Limitations

- Real agricultural datasets are not yet integrated.
- Operational analytical services are not implemented.
- AI models have not been trained or evaluated.
- Farm-level decision accuracy has not been validated.
- Spatial scalability benchmarking remains pending.
- Migration downgrade testing in a disposable database
  remains pending.