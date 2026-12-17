"""
GeoFarmX dataset eligibility filtering engine.

Evaluates source governance, access verification,
licensing, geographic scope and agricultural
variable compatibility.

An eligible candidate is not a guarantee of
successful provider-level data acquisition.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.models.data_source import DataSource

from app.schemas.source_discovery import (
    CoverageMatchStatus,
    DiscoveryStatus,
    ExclusionReason,
    SourceCategory,
)

from app.services.source_registry.variable_matcher import (
    VariableMatchResult,
)


@dataclass(frozen=True)
class SourceEligibilityResult:
    """
    Dataset eligibility decision with
    explainable exclusion reasons.
    """

    exclusion_reasons: tuple[
        ExclusionReason, ...
    ]

    @property
    def is_eligible(self) -> bool:

        return len(
            self.exclusion_reasons
        ) == 0

    @property
    def status(self) -> DiscoveryStatus:

        if self.is_eligible:

            return "eligible_candidate"

        return "excluded"


def evaluate_source_eligibility(
    *,
    source: DataSource,
    coverage_status: CoverageMatchStatus,
    variable_match: VariableMatchResult,
    requested_categories: Sequence[
        SourceCategory
    ] | None = None,
) -> SourceEligibilityResult:
    """
    Determine whether a source is eligible
    for further acquisition checks.

    All applicable exclusion reasons are retained.
    """

    reasons: list[ExclusionReason] = []

    # ==========================================
    # 1. Source enabled status
    # ==========================================

    if source.is_enabled is not True:

        reasons.append(
            "source_disabled"
        )

    # ==========================================
    # 2. Access verification
    # ==========================================

    if source.access_status != "available":

        reasons.append(
            "access_not_verified"
        )

    # ==========================================
    # 3. Licensing permission
    # ==========================================

    if source.license_status != "permitted":

        reasons.append(
            "license_not_permitted"
        )

    # ==========================================
    # 4. Licence verification completeness
    # ==========================================

    if (
        not source.license_identifier
        or not source.license_identifier.strip()
        or source.license_checked_at is None
    ):

        reasons.append(
            "license_verification_missing"
        )

    # ==========================================
    # 5. Geographic coverage
    # ==========================================

    if coverage_status == "outside_coverage":

        reasons.append(
            "outside_coverage"
        )

    elif coverage_status != "registry_scope_match":

        reasons.append(
            "coverage_unverified"
        )

    # ==========================================
    # 6. Requested dataset category
    # ==========================================

    if (
        requested_categories is not None
        and source.category
        not in requested_categories
    ):

        reasons.append(
            "category_not_requested"
        )

    # ==========================================
    # 7. Agricultural variable compatibility
    # ==========================================

    if not variable_match.has_matches:

        reasons.append(
            "no_matching_variables"
        )

    return SourceEligibilityResult(
        exclusion_reasons=tuple(reasons),
    )