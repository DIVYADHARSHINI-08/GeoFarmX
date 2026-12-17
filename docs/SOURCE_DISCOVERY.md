# GeoFarmX Global-to-Local Source Discovery Engine

## 1. Purpose

The Source Discovery Engine identifies agricultural
datasets relevant to a registered agricultural field
and its requested agricultural variables.

It combines trusted Location Intelligence with
registered dataset metadata and governance controls.

## 2. Architecture

Registered agricultural field
    ↓
Location Intelligence Engine
    ↓
Source Registry Repository
    ↓
Geographic Coverage Matcher
    ↓
Agricultural Variable Matcher
    ↓
Dataset Eligibility Engine
    ↓
Source Discovery Response

## 3. Implemented Components

| Component | Responsibility |
|---|---|
| Source Discovery schemas | Request and response validation |
| Source Registry repository | Retrieve datasets and variables |
| Coverage matcher | Geographic scope verification |
| Variable matcher | Agricultural variable compatibility |
| Eligibility engine | Licensing and access governance |
| Discovery service | Discovery orchestration |

## 4. Geographic Coverage

The engine supports registry-level discovery for:

- Global datasets.
- Country-specific datasets.
- Regional dataset metadata.

Country-specific matching requires confirmed,
non-synthetic administrative provenance.

Regional coverage remains unverified until sufficient
structured geographic evidence becomes available.

Registry scope matching does not guarantee actual
provider-level coverage for a field.

## 5. Variable Matching

The engine supports:

- Exact registered variable code matching.
- Enabled-variable filtering.
- Partial variable matches.
- Complete variable matches.
- Missing variable identification.
- Native and canonical unit preservation.
- Evidence type preservation.

Semantic aliases and unit transformations are not
automatically assumed.

## 6. Dataset Eligibility

A source must satisfy:

- Enabled source status.
- Verified available access status.
- Permitted licensing status.
- Documented licence identifier.
- Licence verification date.
- Matching registry geographic scope.
- Requested dataset category.
- At least one enabled matching variable.

All applicable exclusion reasons are retained.

## 7. Provenance

Discovery results retain:

- Farm identifier.
- Field identifier.
- Boundary identifier and version.
- Administrative context.
- Dataset identifier.
- Dataset version.
- Source provider.
- Licensing information.
- Spatial and temporal resolution.
- Matched variable metadata.
- Missing variables.
- Eligibility and exclusion reasons.

## 8. Testing

The discovery-specific test suite contains:

| Test module | Tests |
|---|---:|
| Discovery schemas | 16 |
| Geographic coverage matching | 17 |
| Agricultural variable matching | 15 |
| Dataset eligibility | 18 |
| Discovery orchestration | 12 |
| PostgreSQL integration | 5 |
| Total | 83 |

Integration testing uses isolated database
transactions.

Synthetic test records must not remain in the
production application database.

## 9. Dataset Governance

Discovery does not activate datasets.

The NWIC administrative source remains disabled
because production licensing approval is pending.

Technical boundary validation does not constitute
licensing approval.

## 10. Current Limitations

- No live external provider requests are made.
- Source ranking is not implemented yet.
- Regional matching requires further evidence.
- Field ownership authorization must be enforced
  during API integration.
- Registry integration tests use controlled location
  responses.
- Provider-level availability requires separate
  acquisition checks.
- Repository retrieval may require batching when
  the catalogue grows.

## 11. Future Integration

The Source Discovery Engine will provide candidates
to the Dataset Ranking Engine.

Ranked candidates will subsequently be evaluated
by provider-specific Data Acquisition Adapters.

Acquired and validated observations will be stored
with provenance in the Unified Farm Profile.