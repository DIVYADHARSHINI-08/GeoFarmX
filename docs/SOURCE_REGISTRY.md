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