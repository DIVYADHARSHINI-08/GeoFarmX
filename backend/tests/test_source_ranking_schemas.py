"""
Tests for GeoFarmX dataset ranking schemas.
"""

import pytest

from pydantic import ValidationError

from app.schemas.source_ranking import (
    RankingWeights,
    RankingRequirements,
    SourceRankingRequest,
    RankingCriterionResult,
    VariableRankingGroup,
)


def test_default_ranking_weights():

    weights = RankingWeights()

    assert sum(
        weights.model_dump().values()
    ) == 100

    assert weights.variable_completeness == 30


def test_custom_ranking_weights():

    weights = RankingWeights(
        variable_completeness=40,
        geographic_relevance=20,
        spatial_resolution=10,
        temporal_resolution=10,
        data_freshness=10,
        source_priority=10,
    )

    assert sum(
        weights.model_dump().values()
    ) == 100


def test_invalid_total_weight():

    with pytest.raises(ValidationError):

        RankingWeights(
            variable_completeness=50,
        )


def test_negative_weight_rejected():

    with pytest.raises(ValidationError):

        RankingWeights(
            source_priority=-1,
        )


def test_excessive_weight_rejected():

    with pytest.raises(ValidationError):

        RankingWeights(
            variable_completeness=101,
        )


def test_valid_ranking_requirements():

    requirements = RankingRequirements(
        preferred_spatial_resolution_m=10,
        preferred_temporal_resolution_hours=24,
        maximum_data_age_hours=48,
    )

    assert (
        requirements.preferred_spatial_resolution_m
        == 10
    )


def test_missing_requirements_remain_unknown():

    requirements = RankingRequirements()

    assert (
        requirements.preferred_spatial_resolution_m
        is None
    )

    assert (
        requirements.maximum_data_age_hours
        is None
    )


@pytest.mark.parametrize(
    "value",
    [
        0,
        -10,
        float("inf"),
        float("nan"),
    ],
)
def test_invalid_spatial_resolution(value):

    with pytest.raises(ValidationError):

        RankingRequirements(
            preferred_spatial_resolution_m=value,
        )


def test_evaluated_criterion():

    criterion = RankingCriterionResult(
        criterion="spatial_resolution",
        weight=15,
        status="evaluated",
        score=80,
        explanation="Resolution criterion evaluated.",
    )

    assert criterion.score == 80


def test_unknown_criterion():

    criterion = RankingCriterionResult(
        criterion="data_freshness",
        weight=10,
        status="unknown",
        explanation="Acquisition date unavailable.",
    )

    assert criterion.score is None


def test_unknown_criterion_cannot_have_score():

    with pytest.raises(ValidationError):

        RankingCriterionResult(
            criterion="data_freshness",
            weight=10,
            status="unknown",
            score=100,
            explanation="Invalid fabricated score.",
        )


def test_evaluated_criterion_requires_score():

    with pytest.raises(ValidationError):

        RankingCriterionResult(
            criterion="spatial_resolution",
            weight=15,
            status="evaluated",
            explanation="Missing score.",
        )


def test_out_of_range_score_rejected():

    with pytest.raises(ValidationError):

        RankingCriterionResult(
            criterion="spatial_resolution",
            weight=15,
            status="evaluated",
            score=101,
            explanation="Invalid score.",
        )


def test_default_ranking_request():

    request = SourceRankingRequest()

    assert request.weights.source_priority == 10

    assert (
        request.requirements.maximum_data_age_hours
        is None
    )


def test_empty_variable_ranking_group():

    group = VariableRankingGroup(
        variable_code="soil_ph",
    )

    assert group.ranked_sources == []