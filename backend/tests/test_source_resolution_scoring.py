"""
Tests for geographic and resolution scoring.
"""

import pytest

from app.services.source_registry.resolution_scoring import (
    score_geographic_relevance,
    score_spatial_resolution,
    parse_temporal_resolution_hours,
    score_temporal_resolution,
)


def test_geographic_scope_match():

    result = score_geographic_relevance(
        coverage_status="registry_scope_match",
        weight=20,
    )

    assert result.score == 100.0


def test_outside_geographic_coverage():

    result = score_geographic_relevance(
        coverage_status="outside_coverage",
        weight=20,
    )

    assert result.score == 0.0


def test_unknown_geographic_coverage():

    result = score_geographic_relevance(
        coverage_status="unverified",
        weight=20,
    )

    assert result.score is None


@pytest.mark.parametrize(
    "actual,preferred,expected",
    [
        (10, 10, 100),
        (5, 10, 100),
        (20, 10, 50),
        (100, 10, 10),
    ],
)
def test_spatial_resolution_scoring(
    actual,
    preferred,
    expected,
):

    result = score_spatial_resolution(
        actual_resolution_m=actual,
        preferred_resolution_m=preferred,
        weight=15,
    )

    assert result.score == expected


def test_missing_spatial_resolution():

    result = score_spatial_resolution(
        actual_resolution_m=None,
        preferred_resolution_m=10,
        weight=15,
    )

    assert result.status == "unknown"


def test_missing_spatial_requirement():

    result = score_spatial_resolution(
        actual_resolution_m=10,
        preferred_resolution_m=None,
        weight=15,
    )

    assert result.score is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ("hourly", 1.0),
        ("daily", 24.0),
        ("weekly", 168.0),
        ("30 minutes", 0.5),
        ("6 hours", 6.0),
        ("2 days", 48.0),
    ],
)
def test_temporal_resolution_parser(
    value,
    expected,
):

    assert (
        parse_temporal_resolution_hours(value)
        == expected
    )


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "monthly",
        "static",
        "variable",
        "5-10 days",
        "0 hours",
    ],
)
def test_ambiguous_temporal_resolution(
    value,
):

    assert (
        parse_temporal_resolution_hours(value)
        is None
    )


def test_temporal_resolution_score():

    result = score_temporal_resolution(
        actual_temporal_resolution="daily",
        preferred_resolution_hours=12,
        weight=15,
    )

    assert result.score == 50.0


def test_unknown_temporal_resolution():

    result = score_temporal_resolution(
        actual_temporal_resolution="static",
        preferred_resolution_hours=24,
        weight=15,
    )

    assert result.status == "unknown"


def test_missing_temporal_requirement():

    result = score_temporal_resolution(
        actual_temporal_resolution="hourly",
        preferred_resolution_hours=None,
        weight=15,
    )

    assert result.score is None