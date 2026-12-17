"""
Tests for GeoFarmX individual ranking criteria.
"""

import pytest

from app.services.source_registry.ranking_criteria import (
    evaluated_criterion,
    unknown_criterion,
    score_variable_completeness,
    score_source_priority,
    score_data_freshness,
)


def test_complete_variable_match():

    result = score_variable_completeness(
        requested_variable_codes=[
            "temperature_2m",
            "precipitation",
        ],
        matched_variable_codes=[
            "temperature_2m",
            "precipitation",
        ],
        weight=30,
    )

    assert result.score == 100.0

    assert result.status == "evaluated"


def test_partial_variable_match():

    result = score_variable_completeness(
        requested_variable_codes=[
            "temperature_2m",
            "precipitation",
            "soil_ph",
            "elevation",
        ],
        matched_variable_codes=[
            "temperature_2m",
            "precipitation",
        ],
        weight=30,
    )

    assert result.score == 50.0


def test_no_matching_variables():

    result = score_variable_completeness(
        requested_variable_codes=[
            "soil_ph",
        ],
        matched_variable_codes=[],
        weight=30,
    )

    assert result.score == 0.0

    assert result.status == "evaluated"


def test_missing_variable_requirements():

    result = score_variable_completeness(
        requested_variable_codes=[],
        matched_variable_codes=[],
        weight=30,
    )

    assert result.status == "unknown"

    assert result.score is None


def test_duplicate_variables_not_counted_twice():

    result = score_variable_completeness(
        requested_variable_codes=[
            "soil_ph",
            "soil_ph",
            "elevation",
        ],
        matched_variable_codes=[
            "soil_ph",
            "soil_ph",
        ],
        weight=30,
    )

    assert result.score == 50.0


def test_unrequested_variables_not_counted():

    result = score_variable_completeness(
        requested_variable_codes=[
            "soil_ph",
        ],
        matched_variable_codes=[
            "temperature_2m",
        ],
        weight=30,
    )

    assert result.score == 0.0


def test_variable_score_rounding():

    result = score_variable_completeness(
        requested_variable_codes=[
            "soil_ph",
            "elevation",
            "temperature_2m",
        ],
        matched_variable_codes=[
            "soil_ph",
        ],
        weight=30,
    )

    assert result.score == pytest.approx(
        33.3333
    )


@pytest.mark.parametrize(
    "priority,expected_score",
    [
        (0, 100.0),
        (10, 50.0),
        (30, 25.0),
        (90, 10.0),
    ],
)
def test_priority_score(
    priority,
    expected_score,
):

    result = score_source_priority(
        priority=priority,
        weight=10,
    )

    assert result.score == pytest.approx(
        expected_score
    )


def test_missing_priority():

    result = score_source_priority(
        priority=None,
        weight=10,
    )

    assert result.status == "unknown"

    assert result.score is None


def test_negative_priority_rejected():

    with pytest.raises(ValueError):

        score_source_priority(
            priority=-1,
            weight=10,
        )


def test_data_freshness_remains_unknown():

    result = score_data_freshness(
        weight=10,
    )

    assert result.criterion == "data_freshness"

    assert result.status == "unknown"

    assert result.score is None

    assert result.weight == 10


def test_evaluated_criterion_constructor():

    result = evaluated_criterion(
        criterion="variable_completeness",
        weight=30,
        score=80.0,
        explanation="Test criterion.",
    )

    assert result.status == "evaluated"

    assert result.score == 80.0

    assert result.weight == 30


def test_unknown_criterion_constructor():

    result = unknown_criterion(
        criterion="spatial_resolution",
        weight=15,
        explanation="Resolution unavailable.",
    )

    assert result.status == "unknown"

    assert result.score is None

    assert result.weight == 15