"""
GeoFarmX dataset ranking schemas.

Defines configurable ranking weights,
agricultural data requirements, criterion
evidence and explainable ranking results.

Ranking scores are heuristic suitability
scores, not statistical probabilities.
"""

from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.source_discovery import (
    SourceCategory,
    VariableCode,
)


RankingCriterion = Literal[
    "variable_completeness",
    "geographic_relevance",
    "spatial_resolution",
    "temporal_resolution",
    "data_freshness",
    "source_priority",
]


CriterionStatus = Literal[
    "evaluated",
    "unknown",
]


class RankingWeights(BaseModel):
    """
    Configurable percentage weights.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    variable_completeness: int = Field(
        default=30,
        ge=0,
        le=100,
    )

    geographic_relevance: int = Field(
        default=20,
        ge=0,
        le=100,
    )

    spatial_resolution: int = Field(
        default=15,
        ge=0,
        le=100,
    )

    temporal_resolution: int = Field(
        default=15,
        ge=0,
        le=100,
    )

    data_freshness: int = Field(
        default=10,
        ge=0,
        le=100,
    )

    source_priority: int = Field(
        default=10,
        ge=0,
        le=100,
    )

    @model_validator(mode="after")
    def validate_total_weight(self):

        total = sum(
            self.model_dump().values()
        )

        if total != 100:

            raise ValueError(
                "Ranking weights must total 100."
            )

        return self


class RankingRequirements(BaseModel):
    """
    Explicit data suitability requirements.

    Missing requirements must not be replaced
    with undocumented assumptions.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    preferred_spatial_resolution_m: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    preferred_temporal_resolution_hours: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    maximum_data_age_hours: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )


class SourceRankingRequest(BaseModel):
    """
    Configurable dataset ranking policy.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    weights: RankingWeights = Field(
        default_factory=RankingWeights,
    )

    requirements: RankingRequirements = Field(
        default_factory=RankingRequirements,
    )


class RankingCriterionResult(BaseModel):
    """
    Explainable assessment of one ranking criterion.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    criterion: RankingCriterion

    weight: int = Field(
        ge=0,
        le=100,
    )

    status: CriterionStatus

    score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    explanation: str = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_score_status(self):

        if (
            self.status == "evaluated"
            and self.score is None
        ):

            raise ValueError(
                "Evaluated criteria require a score."
            )

        if (
            self.status == "unknown"
            and self.score is not None
        ):

            raise ValueError(
                "Unknown criteria must not contain a score."
            )

        return self


class RankedSource(BaseModel):
    """
    Explainable ranking result for an
    eligible dataset candidate.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    source_id: UUID

    source_code: str

    provider: str

    dataset_name: str

    category: SourceCategory

    rank: int = Field(
        ge=1,
    )

    score_lower_bound: float = Field(
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    score_upper_bound: float = Field(
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    evaluated_weight: int = Field(
        ge=0,
        le=100,
    )

    matched_variable_codes: list[VariableCode]

    missing_variable_codes: list[VariableCode] = Field(
        default_factory=list,
    )

    criterion_results: list[
        RankingCriterionResult
    ]

    requires_acquisition_check: Literal[True] = True

    @model_validator(mode="after")
    def validate_score_bounds(self):

        if (
            self.score_lower_bound
            > self.score_upper_bound
        ):

            raise ValueError(
                "Lower score bound cannot exceed "
                "upper score bound."
            )

        return self


class VariableRankingGroup(BaseModel):
    """
    Ranked source candidates for one
    agricultural variable.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    variable_code: VariableCode

    ranked_sources: list[RankedSource] = Field(
        default_factory=list,
    )


class SourceRankingResponse(BaseModel):
    """
    Field-specific dataset ranking results.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    farm_id: UUID

    field_id: UUID

    boundary_id: UUID

    boundary_version: int = Field(
        ge=1,
    )

    weights: RankingWeights

    requirements: RankingRequirements

    variable_rankings: list[
        VariableRankingGroup
    ] = Field(
        default_factory=list,
    )

    unavailable_variable_codes: list[
        VariableCode
    ] = Field(
        default_factory=list,
    )

    ranking_method: Literal[
        "weighted_metadata_scoring_v1"
    ] = "weighted_metadata_scoring_v1"

    scientifically_validated: Literal[False] = False

    provider_availability_confirmed: Literal[
        False
    ] = False