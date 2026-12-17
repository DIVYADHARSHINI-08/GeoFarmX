
# GeoFarmX Database-backed Location Intelligence Engine

## 1. Overview

The Location Intelligence Engine identifies geographical
and administrative context for registered agricultural
field boundaries.

The engine uses PostgreSQL and PostGIS for whole-field
spatial analysis.

Database-backed administrative lookup is the default
operational mode.

Explicit local GeoJSON datasets remain supported for
controlled testing and legacy compatibility.

## 2. Architecture

Field Boundary Repository
    -> Location Service
    -> Administrative Region Service
    -> Administrative Boundary Repository
    -> PostGIS Spatial Queries
    -> Hierarchical Region Resolver
    -> Location Intelligence API

## 3. Core Files

- app/repositories/administrative_boundary_repository.py
- app/services/administrative/database_region_resolver.py
- app/services/administrative_region_service.py
- app/services/location_service.py
- app/schemas/location.py
- app/api/v1/locations.py

## 4. Dataset Eligibility

Administrative datasets must satisfy the following
requirements before operational lookup:

- Dataset activation enabled.
- Technical validation completed.
- Dataset licensing permitted.
- License verification timestamp available.
- Expected and actual feature counts consistent.
- Valid dataset bundle version.
- Explicit synthetic classification.
- Registered and enabled source.
- Source access available.
- Source licensing permitted.

Synthetic data is excluded by default.

## 5. Spatial Resolution

The engine uses:

- Spatial bounding-box filtering.
- ST_Relate for positive-area interior overlap.
- ST_Covers for whole-field coverage.
- Country-state-district parent relationships.
- Dataset source and version consistency.

Administrative identification does not rely solely
on the field centroid.

Boundary-only contact with a neighbouring region
does not constitute positive-area overlap.

## 6. Resolution Statuses

| Status | Meaning |
|--------|---------|
| resolved | Complete, unique administrative hierarchy |
| ambiguous | Multiple overlapping administrative regions |
| unresolved | Incomplete coverage or restricted region |
| not_configured | No eligible administrative datasets |

Confirmed administrative ancestors are retained when
a lower administrative level cannot be resolved.

Restricted district features cannot be assigned as
ordinary administrative regions.

## 7. Administrative Provenance

The location response includes:

- Administrative level.
- Dataset identifier.
- Registered source identifier.
- Administrative boundary identifier.
- Feature code.
- Dataset provider.
- Dataset name.
- Bundle version.
- License metadata.
- Source metadata URL.
- SHA-256 checksum.
- Synthetic data classification.

## 8. API

Endpoint:

GET /api/v1/farms/{farm_id}/fields/{field_id}/location

Optional query parameter:

boundary_version

The API preserves:

- Authentication.
- Field ownership verification.
- Historical boundary selection.
- Field area.
- Centroid.
- Representative point.
- Spatial bounding box.
- Administrative context.

## 9. Automated Testing

Testing completed on 17 December 2026.

| Test Suite | Passed |
|------------|-------:|
| Administrative boundary governance | 13 |
| NWIC source catalogue | 5 |
| Administrative dataset loader | 9 |
| Administrative importer integration | 7 |
| Administrative boundary repository | 5 |
| Database region resolver | 10 |
| Existing Location Intelligence | 7 |
| PostGIS location integration | 10 |
| Total | 66 |

Results:

- Passed: 66
- Failed: 0
- Combined execution time: 25.46 seconds
- Dependency deprecation warnings: 1
- Test transaction isolation: Passed
- Persisted synthetic sources: 0

The PostGIS integration tests use real database
operations with controlled synthetic administrative
geometries.

The integration API test mocks token authentication
while exercising the actual location service and
database queries.

## 10. PostGIS Integration Scenarios

Successfully tested:

1. Complete administrative hierarchy resolution.
2. Cross-district field ambiguity.
3. Restricted district exclusion.
4. Fields outside dataset coverage.
5. Boundary-only contact.
6. Synthetic data exclusion by default.
7. Disabled source exclusion.
8. Inactive administrative dataset exclusion.
9. Field ownership restrictions.
10. Location API integration.

## 11. Current NWIC Dataset Status

- Administrative datasets: 3
- Stored boundary features: 770
- Validated boundary features: 768
- Classification review features: 2
- Invalid stored geometries: 0
- Technical validation: Completed
- License status: Unknown
- Dataset activation: Inactive
- Production activation: Not approved

Real NWIC records were not modified during integration
testing.

Operational lookup using real NWIC administrative
boundaries requires separate licensing review,
explicit non-synthetic provenance and governed
dataset activation.

## 12. Known Limitations

- Administrative boundary datasets are not guaranteed
  to represent current official administrative divisions.
- Exact geometric containment is not guaranteed for
  every district.
- Country, state and district resolution currently
  requires a consistent source and bundle hierarchy.
- Real NWIC operational lookup remains inactive.
- Dependency deprecation warning requires separate
  maintenance review.

## 13. Next Development Stage

Phase 6.4F: Frontend Location Intelligence integration.

Subsequent development:

- Global-to-local data source discovery.
- Dataset eligibility and ranking.
- Environmental data acquisition.
- Unified Farm Profile integration.
