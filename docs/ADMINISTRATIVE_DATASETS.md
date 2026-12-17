
# GeoFarmX Administrative Dataset Infrastructure

## 1. Overview

GeoFarmX implements a versioned administrative boundary
infrastructure using PostgreSQL and PostGIS.

The infrastructure supports country, state and district
identification for registered agricultural field boundaries.

The initial implementation covers India while preserving
a globally extensible database architecture.

## 2. Data Source

- Provider: NWIC / Survey of India
- Source registry code: nwic_india_administrative
- Bundle version: nwic_validation_v1
- Country code: IN
- Native source CRS: EPSG:7755
- Stored CRS: EPSG:4326
- Equal-area validation CRS: EPSG:6933

Source landing pages:

- https://nwdp.nwic.gov.in/dataset/state-boundary
- https://nwdp.nwic.gov.in/dataset/district-boundary

ADM0 represents derived national administrative coverage,
constructed from the union of the ADM1 source geometries.

It is not an authoritative international boundary.

## 3. Dataset Selection

The original geoBoundaries datasets were investigated.

Identified issues included:

- Incorrect ADM0 feature identification.
- ADM2 metadata and downloaded feature count mismatch.
- Geographic inconsistency between administrative levels.

The NWIC state and district datasets were selected as
the more internally consistent validation candidates.

The original downloaded datasets remain preserved
for research traceability.

## 4. Dataset Inventory

| Level | Description | Features |
|-------|-------------|---------:|
| ADM0 | Derived national coverage | 1 |
| ADM1 | States and Union Territories | 36 |
| ADM2 | District features | 733 |
| Total | Administrative features | 770 |

These counts represent the source snapshot, not a
guarantee of current administrative completeness.

## 5. Geometry Quality Assessment

- Repaired state geometries: 1
- Repaired district geometries: 13
- Total documented geometry repairs: 14
- Invalid stored geometries: 0

The repair procedure used PostGIS ST_MakeValid.

Original source geometries were preserved separately.

## 6. Classification Review

Two source district features require additional review:

- nwic:adm2:731 — Mirpur
- nwic:adm2:732 — Muzaffarabad

Both features are preserved for provenance and
hierarchy validation but excluded from ordinary
district lookup.

Source territorial classifications are not treated
as independent authoritative territorial determinations.

## 7. Database Storage

The administrative infrastructure uses:

- data_sources
- source_variables
- administrative_boundary_datasets
- administrative_boundaries

Implemented capabilities:

- Versioned datasets.
- SHA-256 checksums.
- Source attribution.
- Administrative parent relationships.
- MultiPolygon geometry storage.
- Spatial indexes.
- Licensing governance.
- Quality flags.
- Classification review.
- Activation controls.

## 8. Transactional Import

The importer supports:

- Validation before insertion.
- Atomic import transactions.
- Country-to-state-to-district insertion order.
- Duplicate import prevention.
- Automatic rollback on failure.
- Inactive dataset registration.
- Preservation of provenance metadata.

## 9. Spatial Validation Results

| Metric | Result |
|--------|-------:|
| State-to-country relationships | 36 |
| District-to-state relationships | 733 |
| Total spatial relationships | 769 |
| Relationship failures | 0 |
| Parent coverage groups | 37 |
| Coverage failures | 0 |
| Minimum state coverage | 100% |
| Minimum district coverage | 99.99997476% |
| Exact district containment relationships | 218 |
| Invalid stored geometries | 0 |

Project-defined acceptance thresholds:

- Minimum area coverage: 99%.
- Maximum excess overlapping area: 0.01%.

The thresholds are internal engineering acceptance
criteria and not official boundary accuracy standards.

Exact topological containment is not guaranteed for
every district. Fields near administrative boundaries
require conservative location resolution.

The validation assesses parent-child coverage and
overlap among features sharing a parent.

## 10. Automated Testing

Testing completed on 17 December 2026.

| Test Suite | Passed |
|------------|-------:|
| Boundary governance | 13 |
| NWIC source catalogue | 5 |
| Dataset loader | 9 |
| Importer integration | 7 |
| Total | 34 |

- Failed tests: 0
- Full test suite duration: 18.67 seconds
- Persisted synthetic test datasets: 0
- Transaction isolation: Passed

Run from the backend directory with the local
PostgreSQL/PostGIS database configured.

Set RUN_DATABASE_TESTS=1 before running real
database integration tests.

The NWIC-specific verification tests require
the validated local dataset to be available.

## 11. Current Governance Status

| Property | Status |
|----------|--------|
| Dataset technical validation | Validated |
| Validated boundary features | 768 |
| Classification review features | 2 |
| License status | Unknown |
| Source access status | Unknown |
| Dataset activation | Inactive |
| Source enabled | False |
| Production activation | Not approved |

Technical validation does not constitute legal
licensing approval.

Production activation requires separate verification
of applicable dataset usage and redistribution terms.

## 12. Data Storage Policy

Raw and processed datasets are stored locally under:

data/administrative/raw/

Large GeoJSON files, original archives and local
validation outputs must not be committed to Git.

The repository stores implementation code,
tests and technical documentation.

## 13. Future Integration

The Location Intelligence Engine will use eligible
administrative datasets to identify:

- Country context.
- State context.
- District context.
- Ambiguous or cross-boundary fields.
- Dataset provenance.

Only datasets satisfying activation, licensing
and validation governance requirements may be
used during normal operational lookup.
