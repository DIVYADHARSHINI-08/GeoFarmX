# GeoFarmX Source Registry

## 1. Purpose

The Source Registry provides a standardized metadata
catalogue for geographical, agricultural and environmental
data sources used by GeoFarmX.

It supports future location-aware source discovery,
dataset selection, acquisition, provenance tracking and
scientific decision-support services.

## 2. Supported Data Categories

- Satellite
- Weather
- Climate
- Soil
- Terrain
- Water
- Crop
- Administrative
- Knowledge

## 3. Metadata Components

Every source describes:

- Unique source code
- Data provider
- Dataset name and version
- Geographical coverage
- Available variables and units
- Evidence type
- Native spatial resolution
- Temporal resolution
- Update frequency
- Access method
- Access verification status
- Licence and attribution
- Known limitations
- Registry status

## 4. Dataset Lifecycle

### Candidate

A potential data source that has been identified
but is not yet approved for operational selection.

### Active

A source with recorded verified access
and permitted licensing.

Active status does not guarantee suitability
for every registered field.

### Disabled

A source excluded from operational selection.

## 5. Scientific Integrity Principles

GeoFarmX must distinguish between:

- Direct field measurements
- Satellite-derived estimates
- Gridded model outputs
- Reanalysis datasets
- Administrative records
- User-provided information
- Derived indicators
- Model predictions
- Published references

The native resolution of a dataset must be retained.

Coarse-resolution regional data must not be presented
as direct field-level measurements.

Missing data must not be fabricated.

## 6. Activation Requirements

A source cannot become active unless:

- Access verification has been recorded.
- Permitted licensing has been recorded.
- Licence name and reference URL are available.
- Automated access has a defined base URL.

Metadata validation does not independently verify
external service availability or legal permissions.

## 7. Geographic Architecture

GeoFarmX supports:

- Global baseline datasets
- Country-specific datasets
- Regional datasets
- Field-specific observations through later integration

The initial prototype is intended for India.

The global platform architecture is retained.

## 8. Current Implementation

Task 6.1 establishes the metadata validation layer.

The implementation is independent of external
data services and uses synthetic metadata tests.

## 9. Current Limitations

- Real provider metadata verification is pending.
- Registry database integration is pending.
- Country codes are validated by format only.
- Coverage extents are preliminary spatial filters.
- Detailed coverage geometry is pending.
- Antimeridian-crossing extents are not yet supported.
- Data source ranking is pending.
- Automated access and licence verification are pending.
- Live environmental data acquisition is pending.

## 10. Registry Database Integration

The Source Registry uses existing PostgreSQL tables:

- data_sources
- source_variables

No additional database tables were introduced.

### Metadata Mapping

The validation layer is mapped to the existing
database schema through a dedicated mapping module.

Supported transformations include:

- source_code to code
- water to hydrology
- user_provided to user_reported
- published_reference to reference_knowledge
- unverified to unknown
- verified access to available
- variable name to display_name
- variable unit to native_unit

### Registry Operations

- Dataset registration
- Dataset retrieval
- Dataset filtering
- Variable registration and retrieval
- Duplicate source prevention
- Controlled source activation
- Source deactivation

### Transaction Management

Source registration and variable creation are
performed within a nested database transaction.

The caller remains responsible for the final commit.

### Scientific Integrity

Angular spatial resolutions are preserved in
their native units.

Canonical variable units are not assigned until
scientific data harmonization is performed.

### Current Limitations

- One country code per source record.
- Regional coverage requires a region name.
- Structured coverage extents are not persisted.
- Boolean variables are not supported.
- Candidate and disabled records share an
  is_enabled value of false.
- Evidence type is persisted at variable level.
- Real data provider verification remains pending.
- Administrative authorization and public API
  integration remain pending.

## Administrative Boundary Data Quality

### Downloaded datasets

Provider: geoBoundaries
Collection: gbOpen
Country: India

### ADM0

Expected features: 1
Actual features: 1

Issue:
The national boundary contains an unexpected
Puducherry feature label and IN-PY identifier.

Status:
Quarantined pending geometry and metadata verification.

### ADM1

Expected features: 36
Actual features: 36

Geometry validation:
36 valid geometries.
0 invalid geometries.

Raw dataset size: 44.03 MiB.

Status:
Passed initial structural and PostGIS geometry validation.
Licence and remaining import checks are pending.

### ADM2

Expected features: 736
Actual features: 735

Issue:
Downloaded feature count differs from the
provider-reported expected count.

Status:
Quarantined pending reconciliation.

### Infrastructure Decision

Administrative boundaries are stored in dedicated
versioned PostGIS tables.

GiST spatial indexing supports efficient querying
of full-resolution administrative geometries.

Administrative levels are managed independently.

Original provider data and provenance are preserved.

The database does not activate datasets whose
expected and actual feature counts differ.

Dataset geometry must be valid and non-empty.