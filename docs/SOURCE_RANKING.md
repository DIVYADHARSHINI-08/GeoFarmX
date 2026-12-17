# GeoFarmX Dataset Ranking Engine

## Purpose

Prioritize eligible agricultural datasets using
explainable weighted metadata-based scoring.

## Ranking Criteria

| Criterion | Default Weight |
|---|---:|
| Variable completeness | 30% |
| Geographic relevance | 20% |
| Spatial resolution | 15% |
| Temporal resolution | 15% |
| Data freshness | 10% |
| Source priority | 10% |

Weights are configurable and must total 100%.

## Implemented Features

- Variable completeness scoring.
- Geographic registry scope scoring.
- Spatial resolution suitability scoring.
- Fixed temporal resolution parsing.
- Temporal resolution suitability scoring.
- Registry source priority scoring.
- Unknown data freshness handling.
- Weighted lower and upper score bounds.
- Evaluated criterion weight.
- Explainable criterion results.
- Variable-specific candidate rankings.
- Deterministic tie-breaking.
- Excluded dataset protection.
- PostgreSQL registry integration.

## Ranking Policy

Candidates are ordered by supported lower score,
followed by evaluated weight and source code.

Unknown criteria contribute uncertainty rather than
fabricated suitability evidence.

## Limitations

Ranking weights are heuristic engineering choices.

Registry coverage does not establish actual
provider-level field coverage.

Spatial resolution does not establish data accuracy.

Data freshness requires actual temporal evidence.

A shared set of ranking requirements applies to each
requested variable in a ranking request.

Ranking bounds are not statistical confidence
intervals.

External provider availability remains unconfirmed
until acquisition checks are completed.

## Testing

The Ranking Engine test suite contains 73 tests,
including two real PostgreSQL integration tests.

Test records are transaction-local and rolled back.

## Next Integration

The Dataset Ranking Engine supplies ranked candidates
to the provider-specific Data Acquisition Adapters.