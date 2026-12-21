import json

from datetime import date, timedelta

import pytest

from app.services.geo_decision.crop_constraints import (
    DailyRainfall,
    CropConstraintError,
    aggregate_annual_rainfall,
    screen_annual_rainfall,
)


def make_year(total, year=2025):

    start = date(year, 1, 1)

    days = (
        date(year + 1, 1, 1) - start
    ).days

    # Place the test total on the first day to avoid
    # floating-point boundary ambiguity in these tests.
    return [
        DailyRainfall(
            start + timedelta(days=index),
            total if index == 0 else 0,
        )
        for index in range(days)
    ]


@pytest.mark.parametrize(
    "year,expected",
    [
        (2024, 366),
        (2025, 365),
        (2026, 365),
    ],
)
def test_calendar_year_aggregation(
    year, expected
):

    result = aggregate_annual_rainfall(
        make_year(1200, year),
        year,
    )

    assert result["valid_days"] == expected

    assert result["missing_days"] == 0

    assert result["coverage_fraction"] == 1

    assert result["annual_rainfall_mm"] == 1200


@pytest.mark.parametrize(
    "code,value,expected",
    [
        ("csv", 499, "outside_published_range"),
        ("csv", 500, "within_absolute_range"),
        ("csv", 1000, "within_optimal_range"),
        ("csv", 1500, "within_optimal_range"),
        ("csv", 5000, "within_absolute_range"),
        ("csv", 5001, "outside_published_range"),
        ("soy", 450, "within_absolute_range"),
        ("soy", 600, "within_optimal_range"),
        ("soy", 1500, "within_optimal_range"),
        ("soy", 1801, "outside_published_range"),
        ("alf", 350, "within_absolute_range"),
        ("alf", 600, "within_optimal_range"),
        ("alf", 1200, "within_optimal_range"),
        ("alf", 2701, "outside_published_range"),
    ],
)
def test_reference_screening(
    code, value, expected
):

    result = screen_annual_rainfall(
        code,
        make_year(value),
        2025,
    )

    assert result["status"] == expected


def test_incomplete_year_withheld():

    result = screen_annual_rainfall(
        "csv",
        make_year(1200)[:-1],
        2025,
    )

    assert result["status"] == "insufficient_data"

    assert result["annual_evidence"][
        "annual_rainfall_mm"
    ] is None


def test_empty_year_withheld():

    result = screen_annual_rainfall(
        "csv", [], 2025
    )

    assert result["status"] == "insufficient_data"


def test_zero_rainfall_preserved():

    result = aggregate_annual_rainfall(
        make_year(0), 2025
    )

    assert result["annual_rainfall_mm"] == 0


def test_duplicate_dates_rejected():

    observations = make_year(1200)

    observations.append(observations[0])

    with pytest.raises(CropConstraintError):

        aggregate_annual_rainfall(
            observations, 2025
        )


def test_cross_year_rejected():

    with pytest.raises(CropConstraintError):

        aggregate_annual_rainfall(
            make_year(1200, 2024),
            2025,
        )


@pytest.mark.parametrize(
    "value",
    [
        -1,
        None,
        True,
        "10",
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_rainfall_rejected(value):

    with pytest.raises(CropConstraintError):

        aggregate_annual_rainfall(
            [
                DailyRainfall(
                    date(2025, 1, 1),
                    value,
                )
            ],
            2025,
        )


def test_no_unsupported_analytical_claim():

    result = screen_annual_rainfall(
        "csv",
        make_year(1200),
        2025,
    )

    assert result["suitability_score"] is None

    assert result["prediction_performed"] is False

    assert result["recommendation_generated"] is False

    assert result["decision_readiness_assessed"] is False


def test_serializable_result():

    result = screen_annual_rainfall(
        "soy",
        make_year(1000),
        2025,
    )

    json.dumps(
        result,
        allow_nan=False,
    )


def test_deterministic_aggregation():

    observations = make_year(1200)

    first = aggregate_annual_rainfall(
        observations, 2025
    )

    second = aggregate_annual_rainfall(
        reversed(observations), 2025
    )

    assert first == second
