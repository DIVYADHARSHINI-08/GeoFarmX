"""
GeoFarmX individual dataset ranking criteria.

Implements explainable metadata-based
ranking functions.

Scores represent heuristic suitability,
not statistical probabilities or guarantees
of agricultural data quality.
"""

from collections.abc import Sequence

from app.schemas.source_ranking import (
    RankingCriterion,
    RankingCriterionResult,
)


PRIORITY_SCALE = 10.0


def evaluated_criterion(
    *,
    criterion: RankingCriterion,
    weight: int,
    score: float,
    explanation: str,
) -> RankingCriterionResult:
    """
    Construct an evaluated ranking criterion.
    """

    return RankingCriterionResult(
        criterion=criterion,
        weight=weight,
        status="evaluated",
        score=round(score, 4),
        explanation=explanation,
    )


def unknown_criterion(
    *,
    criterion: RankingCriterion,
    weight: int,
    explanation: str,
) -> RankingCriterionResult:
    """
    Construct a criterion without sufficient
    supporting evidence.

    No score is fabricated.
    """

    return RankingCriterionResult(
        criterion=criterion,
        weight=weight,
        status="unknown",
        score=None,
        explanation=explanation,
    )


def score_variable_completeness(
    *,
    requested_variable_codes: Sequence[str],
    matched_variable_codes: Sequence[str],
    weight: int,
) -> RankingCriterionResult:
    """
    Score completeness using the proportion
    of requested variables supported by a
    registered data source.
    """

    requested = set(
        requested_variable_codes
    )

    matched = set(
        matched_variable_codes
    )

    if not requested:

        return unknown_criterion(
            criterion="variable_completeness",
            weight=weight,
            explanation=(
                "No agricultural variable "
                "requirements were provided."
            ),
        )

    valid_matches = requested.intersection(
        matched
    )

    requested_count = len(
        requested
    )

    matched_count = len(
        valid_matches
    )

    score = (
        100.0
        * matched_count
        / requested_count
    )

    return evaluated_criterion(
        criterion="variable_completeness",
        weight=weight,
        score=score,
        explanation=(
            f"Source supports {matched_count} "
            f"of {requested_count} unique "
            "requested agricultural variables."
        ),
    )


def score_source_priority(
    *,
    priority: int | None,
    weight: int,
) -> RankingCriterionResult:
    """
    Score the registered source preference.

    Lower numeric priority represents higher
    preference.

    Registry preference does not establish
    scientific reliability.
    """

    if priority is None:

        return unknown_criterion(
            criterion="source_priority",
            weight=weight,
            explanation=(
                "Registered source priority "
                "is unavailable."
            ),
        )

    if priority < 0:

        raise ValueError(
            "Source priority must be non-negative."
        )

    score = (
        100.0
        / (
            1.0
            + priority / PRIORITY_SCALE
        )
    )

    return evaluated_criterion(
        criterion="source_priority",
        weight=weight,
        score=score,
        explanation=(
            f"Registered priority is {priority}. "
            "Lower numerical priority indicates "
            "greater registry preference."
        ),
    )


def score_data_freshness(
    *,
    weight: int,
) -> RankingCriterionResult:
    """
    Data freshness cannot be established
    from source registry metadata alone.

    Actual observation dates, forecast
    validity periods or verified temporal
    coverage are required.
    """

    return unknown_criterion(
        criterion="data_freshness",
        weight=weight,
        explanation=(
            "Actual observation time or forecast "
            "validity information is unavailable "
            "during metadata-only source ranking. "
            "Freshness requires provider-level "
            "temporal evidence."
        ),
    )