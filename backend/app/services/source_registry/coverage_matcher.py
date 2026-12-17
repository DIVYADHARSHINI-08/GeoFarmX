"""
GeoFarmX geographic coverage matching engine.

Evaluates registered dataset coverage against
trusted administrative location intelligence.

Registry scope matching does not establish
provider-level spatial or temporal availability.
"""

from app.schemas.location import AdministrativeContext

from app.schemas.source_discovery import (
    CoverageScope,
    CoverageMatchStatus,
)


def get_confirmed_country_code(
    context: AdministrativeContext,
) -> str | None:
    """
    Return a country code only when supported
    by confirmed, non-synthetic administrative
    boundary provenance.
    """

    if context.status == "not_configured":

        return None

    if context.region is None:

        return None

    if context.resolved_level not in (0, 1, 2):

        return None

    if context.reason in {
        "dataset_eligibility_changed",
        "dataset_hierarchy_mismatch",
    }:

        return None

    if (
        context.source is not None
        and context.source.is_synthetic
    ):

        return None

    if any(
        source.is_synthetic
        for source in context.level_sources
    ):

        return None

    country_sources = [
        source
        for source in context.level_sources
        if source.admin_level == 0
    ]

    if len(country_sources) != 1:

        return None

    return context.region.country_code


def match_geographic_coverage(
    *,
    coverage_scope: CoverageScope,
    country_code: str | None,
    region_name: str | None,
    context: AdministrativeContext,
) -> CoverageMatchStatus:
    """
    Match a dataset's registered geographic
    scope against trusted field context.

    Global:
        Registry scope match without requiring
        a resolved administrative hierarchy.

    Country:
        Requires a confirmed country code.

    Regional:
        Requires additional geographic verification
        because the registry currently stores only
        the regional name, not a verified coverage
        geometry or administrative level.
    """

    if coverage_scope == "global":

        if (
            country_code is not None
            or region_name is not None
        ):

            return "unverified"

        return "registry_scope_match"

    if coverage_scope not in {
        "country",
        "regional",
    }:

        return "unverified"

    if (
        country_code is None
        or len(country_code) != 2
        or not country_code.isascii()
        or not country_code.isalpha()
        or country_code != country_code.upper()
    ):

        return "unverified"

    if (
        coverage_scope == "country"
        and region_name is not None
    ):

        return "unverified"

    if coverage_scope == "regional":

        if (
            region_name is None
            or not region_name.strip()
        ):

            return "unverified"

    confirmed_country = (
        get_confirmed_country_code(context)
    )

    if confirmed_country is None:

        return "unverified"

    if confirmed_country != country_code:

        return "outside_coverage"

    if coverage_scope == "country":

        return "registry_scope_match"

    # Regional names alone are insufficient
    # to establish geographical coverage.
    #
    # A future coverage geometry or verified
    # administrative identifier is required.

    return "unverified"