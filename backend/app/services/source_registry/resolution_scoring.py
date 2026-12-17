"""
GeoFarmX geographic and resolution scoring.

Scores registry-level geographic relevance,
spatial resolution and temporal resolution
against explicit agricultural requirements.

Missing or ambiguous metadata is not converted
into fabricated suitability scores.
"""

import math
import re

from app.schemas.source_ranking import (
    RankingCriterionResult,
)

from app.schemas.source_discovery import (
    CoverageMatchStatus,
)

from app.services.source_registry.ranking_criteria import (
    evaluated_criterion,
    unknown_criterion,
)


def score_geographic_relevance(
    *,
    coverage_status: CoverageMatchStatus,
    weight: int,
) -> RankingCriterionResult:

    if coverage_status == "registry_scope_match":

        return evaluated_criterion(
            criterion="geographic_relevance",
            weight=weight,
            score=100.0,
            explanation=(
                "Registered geographic scope matches "
                "the field context. Actual provider-level "
                "coverage requires acquisition verification."
            ),
        )

    if coverage_status == "outside_coverage":

        return evaluated_criterion(
            criterion="geographic_relevance",
            weight=weight,
            score=0.0,
            explanation=(
                "The registered source scope does "
                "not match the field context."
            ),
        )

    return unknown_criterion(
        criterion="geographic_relevance",
        weight=weight,
        explanation=(
            "Geographic coverage is unverified."
        ),
    )


def valid_positive_number(
    value: float | None,
) -> bool:

    return (
        value is not None
        and math.isfinite(value)
        and value > 0
    )


def score_spatial_resolution(
    *,
    actual_resolution_m: float | None,
    preferred_resolution_m: float | None,
    weight: int,
) -> RankingCriterionResult:

    if not valid_positive_number(
        preferred_resolution_m
    ):

        return unknown_criterion(
            criterion="spatial_resolution",
            weight=weight,
            explanation=(
                "Preferred spatial resolution "
                "has not been specified."
            ),
        )

    if not valid_positive_number(
        actual_resolution_m
    ):

        return unknown_criterion(
            criterion="spatial_resolution",
            weight=weight,
            explanation=(
                "Verified numeric spatial resolution "
                "is unavailable."
            ),
        )

    score = 100.0 * min(
        1.0,
        preferred_resolution_m / actual_resolution_m,
    )

    return evaluated_criterion(
        criterion="spatial_resolution",
        weight=weight,
        score=score,
        explanation=(
            f"Registered spatial resolution is "
            f"{actual_resolution_m} metres; "
            f"preferred resolution is "
            f"{preferred_resolution_m} metres. "
            "Resolution does not establish accuracy."
        ),
    )


def parse_temporal_resolution_hours(
    value: str | None,
) -> float | None:
    """
    Convert explicit fixed temporal intervals
    into hours.

    Ambiguous, calendar-dependent and static
    resolutions remain unknown.
    """

    if value is None:

        return None

    normalized = value.strip().lower()

    fixed_intervals = {
        "hourly": 1.0,
        "daily": 24.0,
        "weekly": 168.0,
    }

    if normalized in fixed_intervals:

        return fixed_intervals[
            normalized
        ]

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*"
        r"(minutes?|hours?|days?|weeks?)",
        normalized,
    )

    if match is None:

        return None

    amount = float(
        match.group(1)
    )

    unit = match.group(2)

    if unit.startswith("minute"):

        hours = amount / 60.0

    elif unit.startswith("hour"):

        hours = amount

    elif unit.startswith("day"):

        hours = amount * 24.0

    else:

        hours = amount * 168.0

    if not valid_positive_number(
        hours
    ):

        return None

    return hours


def score_temporal_resolution(
    *,
    actual_temporal_resolution: str | None,
    preferred_resolution_hours: float | None,
    weight: int,
) -> RankingCriterionResult:

    if not valid_positive_number(
        preferred_resolution_hours
    ):

        return unknown_criterion(
            criterion="temporal_resolution",
            weight=weight,
            explanation=(
                "Preferred temporal resolution "
                "has not been specified."
            ),
        )

    actual_hours = (
        parse_temporal_resolution_hours(
            actual_temporal_resolution
        )
    )

    if actual_hours is None:

        return unknown_criterion(
            criterion="temporal_resolution",
            weight=weight,
            explanation=(
                "An unambiguous fixed temporal "
                "resolution is unavailable."
            ),
        )

    score = 100.0 * min(
        1.0,
        preferred_resolution_hours / actual_hours,
    )

    return evaluated_criterion(
        criterion="temporal_resolution",
        weight=weight,
        score=score,
        explanation=(
            f"Registered temporal interval is "
            f"{actual_hours} hours; "
            f"preferred interval is "
            f"{preferred_resolution_hours} hours. "
            "Temporal resolution is not data freshness."
        ),
    )