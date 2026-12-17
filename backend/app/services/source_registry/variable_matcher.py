"""
GeoFarmX agricultural variable matching engine.

Matches requested agricultural variables against
enabled variables registered for a data source.

Retains variable units, evidence types and
provider-specific metadata.

Variable matching represents metadata compatibility,
not successful data acquisition.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.models.source_variable import SourceVariable

from app.schemas.source_discovery import (
    DiscoveredVariable,
)


@dataclass
class VariableMatchResult:
    """
    Result of agricultural variable matching.
    """

    matched_variables: list[DiscoveredVariable]

    missing_variable_codes: list[str]

    @property
    def matched_count(self) -> int:

        return len(self.matched_variables)

    @property
    def missing_count(self) -> int:

        return len(self.missing_variable_codes)

    @property
    def has_matches(self) -> bool:

        return self.matched_count > 0

    @property
    def is_complete_match(self) -> bool:

        return (
            self.has_matches
            and self.missing_count == 0
        )

    @property
    def match_percentage(self) -> float:

        total = (
            self.matched_count
            + self.missing_count
        )

        if total == 0:

            return 0.0

        return round(
            100.0 * self.matched_count / total,
            2,
        )


def match_source_variables(
    *,
    source_id: UUID,
    requested_variable_codes: Sequence[str],
    source_variables: Sequence[SourceVariable],
) -> VariableMatchResult:
    """
    Identify enabled source variables matching
    the requested agricultural variable codes.

    Requested codes must match registry codes.

    No automatic semantic aliases or unit
    conversions are performed.
    """

    if not requested_variable_codes:

        raise ValueError(
            "At least one variable code is required."
        )

    requested_codes = []

    for code in requested_variable_codes:

        normalized_code = code.strip().lower()

        if not normalized_code:

            raise ValueError(
                "Variable codes must not be blank."
            )

        requested_codes.append(
            normalized_code
        )

    if len(requested_codes) != len(
        set(requested_codes)
    ):

        raise ValueError(
            "Requested variable codes must be unique."
        )

    available_variables = {}

    seen_codes = set()

    for variable in source_variables:

        if variable.source_id != source_id:

            raise ValueError(
                "Variable belongs to a different data source."
            )

        if variable.code in seen_codes:

            raise ValueError(
                "Duplicate registered variable code."
            )

        seen_codes.add(
            variable.code
        )

        if variable.is_enabled is not True:

            continue

        available_variables[
            variable.code
        ] = variable

    matched_variables = []

    missing_variable_codes = []

    for code in requested_codes:

        variable = available_variables.get(
            code
        )

        if variable is None:

            missing_variable_codes.append(
                code
            )

            continue

        matched_variables.append(
            DiscoveredVariable.model_validate(
                variable
            )
        )

    return VariableMatchResult(
        matched_variables=matched_variables,
        missing_variable_codes=missing_variable_codes,
    )