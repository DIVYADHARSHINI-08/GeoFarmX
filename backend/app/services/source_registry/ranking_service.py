"""
GeoFarmX Dataset Ranking Engine.

Ranks eligible source candidates using
configurable weighted metadata criteria.

Missing evidence is represented by score bounds.

Candidates are grouped by requested agricultural
variable instead of treating unrelated datasets
as interchangeable.
"""

from collections.abc import Sequence

from app.schemas.source_discovery import (
    DiscoveredSource,
    SourceDiscoveryResponse,
)

from app.schemas.source_ranking import (
    RankingCriterionResult,
    RankedSource,
    SourceRankingRequest,
    SourceRankingResponse,
    VariableRankingGroup,
)

from app.services.source_registry.ranking_criteria import (
    score_variable_completeness,
    score_source_priority,
    score_data_freshness,
)

from app.services.source_registry.resolution_scoring import (
    score_geographic_relevance,
    score_spatial_resolution,
    score_temporal_resolution,
)


def calculate_score_bounds(
    results: Sequence[RankingCriterionResult],
) -> tuple[float, float, int]:
    """
    Calculate supported lower and potential
    upper suitability scores.

    Unknown criteria contribute zero to the
    lower bound and their full weight to the
    mathematical upper bound.
    """

    if len(results) != 6:

        raise ValueError(
            "Exactly six ranking criteria are required."
        )

    if len({
        result.criterion
        for result in results
    }) != 6:

        raise ValueError(
            "Ranking criteria must be unique."
        )

    total_weight = sum(
        result.weight
        for result in results
    )

    if total_weight != 100:

        raise ValueError(
            "Criterion weights must total 100."
        )

    lower = 0.0

    unknown_weight = 0

    evaluated_weight = 0

    for result in results:

        if result.status == "unknown":

            unknown_weight += result.weight

            continue

        if result.score is None:

            raise ValueError(
                "Evaluated criterion has no score."
            )

        lower += (
            result.weight
            * result.score
            / 100.0
        )

        evaluated_weight += result.weight

    upper = lower + unknown_weight

    return (
        round(lower, 4),
        round(min(100.0, upper), 4),
        evaluated_weight,
    )


class SourceRankingService:
    """
    Produces variable-specific explainable
    dataset ranking results.
    """

    def score_source(
        self,
        *,
        source: DiscoveredSource,
        requested_variable_codes: Sequence[str],
        request: SourceRankingRequest,
    ) -> RankedSource:

        if (
            source.status != "eligible_candidate"
            or source.exclusion_reasons
            or source.coverage.match_status
            != "registry_scope_match"
        ):

            raise ValueError(
                "Only eligible discovery candidates "
                "can be ranked."
            )

        matched_codes = {
            variable.code
            for variable in source.matched_variables
        }

        matched = [
            code
            for code in requested_variable_codes
            if code in matched_codes
        ]

        missing = [
            code
            for code in requested_variable_codes
            if code not in matched_codes
        ]

        if not matched:

            raise ValueError(
                "Ranked sources must support at "
                "least one requested variable."
            )

        weights = request.weights

        requirements = request.requirements

        results = [

            score_variable_completeness(
                requested_variable_codes=(
                    requested_variable_codes
                ),
                matched_variable_codes=matched,
                weight=weights.variable_completeness,
            ),

            score_geographic_relevance(
                coverage_status=(
                    source.coverage.match_status
                ),
                weight=weights.geographic_relevance,
            ),

            score_spatial_resolution(
                actual_resolution_m=(
                    source.spatial_resolution_m
                ),
                preferred_resolution_m=(
                    requirements
                    .preferred_spatial_resolution_m
                ),
                weight=weights.spatial_resolution,
            ),

            score_temporal_resolution(
                actual_temporal_resolution=(
                    source.temporal_resolution
                ),
                preferred_resolution_hours=(
                    requirements
                    .preferred_temporal_resolution_hours
                ),
                weight=weights.temporal_resolution,
            ),

            score_data_freshness(
                weight=weights.data_freshness,
            ),

            score_source_priority(
                priority=source.priority,
                weight=weights.source_priority,
            ),
        ]

        lower, upper, evaluated = (
            calculate_score_bounds(
                results
            )
        )

        return RankedSource(
            source_id=source.source_id,
            source_code=source.source_code,
            provider=source.provider,
            dataset_name=source.dataset_name,
            category=source.category,
            rank=1,
            score_lower_bound=lower,
            score_upper_bound=upper,
            evaluated_weight=evaluated,
            matched_variable_codes=matched,
            missing_variable_codes=missing,
            criterion_results=results,
        )

    def rank(
        self,
        *,
        discovery: SourceDiscoveryResponse,
        request: SourceRankingRequest,
    ) -> SourceRankingResponse:

        scored_sources = []

        seen_sources = set()

        for source in discovery.eligible_sources:

            if source.source_id in seen_sources:

                raise ValueError(
                    "Duplicate eligible source identifier."
                )

            seen_sources.add(
                source.source_id
            )

            scored_sources.append(
                self.score_source(
                    source=source,
                    requested_variable_codes=(
                        discovery.requested_variable_codes
                    ),
                    request=request,
                )
            )

        groups = []

        unavailable = []

        for code in discovery.requested_variable_codes:

            candidates = [
                source
                for source in scored_sources
                if code in source.matched_variable_codes
            ]

            # Sort conservatively using the supported
            # lower bound, then evidence completeness.
            #
            # Source code provides deterministic
            # tie-breaking, not scientific superiority.

            candidates.sort(
                key=lambda source: (
                    -source.score_lower_bound,
                    -source.evaluated_weight,
                    source.source_code,
                )
            )

            ranked = [
                source.model_copy(
                    update={
                        "rank": position,
                    }
                )
                for position, source
                in enumerate(
                    candidates,
                    start=1,
                )
            ]

            groups.append(
                VariableRankingGroup(
                    variable_code=code,
                    ranked_sources=ranked,
                )
            )

            if not ranked:

                unavailable.append(
                    code
                )

        return SourceRankingResponse(
            farm_id=discovery.farm_id,
            field_id=discovery.field_id,
            boundary_id=discovery.boundary_id,
            boundary_version=discovery.boundary_version,
            weights=request.weights,
            requirements=request.requirements,
            variable_rankings=groups,
            unavailable_variable_codes=unavailable,
        )