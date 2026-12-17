"""
Tests for GeoFarmX Dataset Ranking Engine.
"""

from uuid import uuid4

import pytest

from app.schemas.source_discovery import (
    DiscoveredSource,
    DiscoveredVariable,
    DiscoveryCoverage,
    SourceDiscoveryResponse,
)

from app.schemas.source_ranking import (
    SourceRankingRequest,
    RankingCriterionResult,
)

from app.services.source_registry.ranking_service import (
    SourceRankingService,
    calculate_score_bounds,
)


def make_source(
    code,
    variables,
    **overrides,
):

    values = {
        "source_id": uuid4(),
        "source_code": code,
        "provider": "Test Provider",
        "dataset_name": "Test Dataset",
        "category": "weather",
        "coverage": DiscoveryCoverage(
            scope="global",
            match_status="registry_scope_match",
        ),
        "access_method": "api",
        "spatial_resolution_m": 100,
        "temporal_resolution": "hourly",
        "priority": 10,
        "status": "eligible_candidate",
        "matched_variables": [
            DiscoveredVariable(
                id=uuid4(),
                code=variable,
                display_name=variable,
                data_kind="numeric",
                evidence_type="model_prediction",
            )
            for variable in variables
        ],
    }

    values.update(
        overrides
    )

    return DiscoveredSource(
        **values
    )


def make_discovery(
    sources,
    variables,
    excluded=None,
):

    return SourceDiscoveryResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        administrative_context={
            "status": "not_configured",
            "reason": "no_eligible_datasets",
        },
        requested_variable_codes=variables,
        eligible_sources=sources,
        excluded_sources=excluded or [],
    )


def make_request():

    return SourceRankingRequest(
        requirements={
            "preferred_spatial_resolution_m": 100,
            "preferred_temporal_resolution_hours": 1,
        }
    )


def test_complete_score_bounds():

    source = make_source(
        "weather_source",
        ["temperature_2m"],
    )

    result = SourceRankingService().score_source(
        source=source,
        requested_variable_codes=[
            "temperature_2m",
        ],
        request=make_request(),
    )

    assert result.score_lower_bound == 85.0

    assert result.score_upper_bound == 95.0

    assert result.evaluated_weight == 90


def test_missing_requirements_preserved():

    source = make_source(
        "weather_source",
        ["temperature_2m"],
    )

    result = SourceRankingService().score_source(
        source=source,
        requested_variable_codes=[
            "temperature_2m",
        ],
        request=SourceRankingRequest(),
    )

    assert result.evaluated_weight == 60

    assert result.score_lower_bound == 55.0

    assert result.score_upper_bound == 95.0


def test_better_resolution_ranked_first():

    fine = make_source(
        "fine_weather",
        ["temperature_2m"],
        spatial_resolution_m=100,
    )

    coarse = make_source(
        "coarse_weather",
        ["temperature_2m"],
        spatial_resolution_m=1000,
    )

    response = SourceRankingService().rank(
        discovery=make_discovery(
            [coarse, fine],
            ["temperature_2m"],
        ),
        request=make_request(),
    )

    ranked = (
        response.variable_rankings[0]
        .ranked_sources
    )

    assert ranked[0].source_code == "fine_weather"

    assert ranked[0].rank == 1

    assert ranked[1].rank == 2


def test_variable_specific_rankings():

    weather = make_source(
        "weather_source",
        ["temperature_2m"],
    )

    soil = make_source(
        "soil_source",
        ["soil_ph"],
        category="soil",
    )

    response = SourceRankingService().rank(
        discovery=make_discovery(
            [weather, soil],
            [
                "temperature_2m",
                "soil_ph",
            ],
        ),
        request=make_request(),
    )

    assert len(
        response.variable_rankings
    ) == 2

    assert (
        response.variable_rankings[0]
        .ranked_sources[0].source_code
        == "weather_source"
    )

    assert (
        response.variable_rankings[1]
        .ranked_sources[0].source_code
        == "soil_source"
    )


def test_excluded_source_not_ranked():

    excluded = make_source(
        "excluded_source",
        ["temperature_2m"],
        status="excluded",
        exclusion_reasons=[
            "source_disabled",
        ],
    )

    response = SourceRankingService().rank(
        discovery=make_discovery(
            [],
            ["temperature_2m"],
            excluded=[excluded],
        ),
        request=make_request(),
    )

    assert (
        response.variable_rankings[0]
        .ranked_sources
        == []
    )

    assert response.unavailable_variable_codes == [
        "temperature_2m"
    ]


def test_inconsistent_candidate_rejected():

    source = make_source(
        "invalid_source",
        ["temperature_2m"],
        status="excluded",
    )

    with pytest.raises(ValueError):

        SourceRankingService().score_source(
            source=source,
            requested_variable_codes=[
                "temperature_2m",
            ],
            request=make_request(),
        )


def test_deterministic_tie_breaking():

    first = make_source(
        "a_source",
        ["temperature_2m"],
    )

    second = make_source(
        "b_source",
        ["temperature_2m"],
    )

    response = SourceRankingService().rank(
        discovery=make_discovery(
            [second, first],
            ["temperature_2m"],
        ),
        request=make_request(),
    )

    ranked = (
        response.variable_rankings[0]
        .ranked_sources
    )

    assert ranked[0].source_code == "a_source"

    assert ranked[1].source_code == "b_source"


def test_duplicate_source_rejected():

    source = make_source(
        "duplicate_source",
        ["temperature_2m"],
    )

    with pytest.raises(ValueError):

        SourceRankingService().rank(
            discovery=make_discovery(
                [source, source],
                ["temperature_2m"],
            ),
            request=make_request(),
        )


def test_boundary_identity_preserved():

    discovery = make_discovery(
        [],
        ["soil_ph"],
    )

    response = SourceRankingService().rank(
        discovery=discovery,
        request=make_request(),
    )

    assert response.farm_id == discovery.farm_id

    assert response.field_id == discovery.field_id

    assert response.boundary_id == discovery.boundary_id

    assert response.boundary_version == (
        discovery.boundary_version
    )


def test_ranking_not_scientifically_validated():

    response = SourceRankingService().rank(
        discovery=make_discovery(
            [],
            ["soil_ph"],
        ),
        request=make_request(),
    )

    assert not response.scientifically_validated

    assert not response.provider_availability_confirmed


def test_incomplete_criterion_set_rejected():

    criterion = RankingCriterionResult(
        criterion="source_priority",
        weight=100,
        status="evaluated",
        score=100,
        explanation="Test criterion.",
    )

    with pytest.raises(ValueError):

        calculate_score_bounds(
            [criterion]
        )


def test_ranking_explanations_available():

    source = make_source(
        "weather_source",
        ["temperature_2m"],
    )

    result = SourceRankingService().score_source(
        source=source,
        requested_variable_codes=[
            "temperature_2m",
        ],
        request=make_request(),
    )

    assert len(
        result.criterion_results
    ) == 6

    assert all(
        criterion.explanation
        for criterion in result.criterion_results
    )