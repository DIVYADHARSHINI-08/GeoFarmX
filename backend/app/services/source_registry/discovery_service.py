"""
GeoFarmX Global-to-Local Source Discovery Engine.

Combines trusted field location intelligence,
registered dataset metadata, geographic coverage,
agricultural variable matching and source eligibility.

Discovery is read-only and does not activate sources,
modify datasets or perform provider data acquisition.
"""

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.schemas.location import LocationResponse

from app.schemas.source_discovery import (
    DiscoveryCoverage,
    DiscoveredSource,
    SourceDiscoveryRequest,
    SourceDiscoveryResponse,
)

from app.services.source_registry.coverage_matcher import (
    match_geographic_coverage,
)

from app.services.source_registry.variable_matcher import (
    match_source_variables,
)

from app.services.source_registry.eligibility import (
    evaluate_source_eligibility,
)


class SourceDiscoveryService:
    """
    Orchestrates field-specific dataset discovery.
    """

    def __init__(
        self,
        repository: SourceRegistryRepository,
    ) -> None:

        self.repository = repository

    def discover(
        self,
        *,
        location: LocationResponse,
        request: SourceDiscoveryRequest,
    ) -> SourceDiscoveryResponse:
        """
        Discover registered agricultural data sources.

        The location must originate from the trusted
        backend Location Intelligence service after
        field access authorization.
        """

        sources = (
            self.repository.list_sources_with_variables()
        )

        eligible_sources: list[
            DiscoveredSource
        ] = []

        excluded_sources: list[
            DiscoveredSource
        ] = []

        available_codes: set[str] = set()

        for source in sources:

            # ==============================
            # 1. Geographic coverage matching
            # ==============================

            coverage_status = match_geographic_coverage(
                coverage_scope=source.coverage_scope,
                country_code=source.country_code,
                region_name=source.region_name,
                context=location.administrative_context,
            )

            coverage = DiscoveryCoverage(
                scope=source.coverage_scope,
                country_code=source.country_code,
                region_name=source.region_name,
                description=source.coverage_description,
                match_status=coverage_status,
            )

            # ==============================
            # 2. Agricultural variable matching
            # ==============================

            variable_match = match_source_variables(
                source_id=source.id,
                requested_variable_codes=(
                    request.variable_codes
                ),
                source_variables=source.variables,
            )

            # ==============================
            # 3. Source eligibility
            # ==============================

            eligibility = evaluate_source_eligibility(
                source=source,
                coverage_status=coverage_status,
                variable_match=variable_match,
                requested_categories=request.categories,
            )

            # ==============================
            # 4. Discovery metadata
            # ==============================

            result = DiscoveredSource(
                source_id=source.id,
                source_code=source.code,
                provider=source.provider,
                dataset_name=source.dataset_name,
                dataset_version=source.dataset_version,
                category=source.category,
                coverage=coverage,
                access_method=source.access_method,
                license_identifier=source.license_identifier,
                attribution=source.attribution,
                native_spatial_resolution=(
                    source.native_spatial_resolution
                ),
                spatial_resolution_m=(
                    source.spatial_resolution_m
                ),
                temporal_resolution=source.temporal_resolution,
                priority=source.priority,
                matched_variables=(
                    variable_match.matched_variables
                ),
                missing_variable_codes=(
                    variable_match.missing_variable_codes
                ),
                quality_notes=source.quality_notes,
                status=eligibility.status,
                exclusion_reasons=list(
                    eligibility.exclusion_reasons
                ),
            )

            # ==============================
            # 5. Separate eligible and
            #    excluded datasets
            # ==============================

            if eligibility.is_eligible:

                eligible_sources.append(
                    result
                )

                available_codes.update(
                    variable.code
                    for variable in (
                        variable_match.matched_variables
                    )
                )

            else:

                excluded_sources.append(
                    result
                )

        # ==================================
        # 6. Combined variable availability
        # ==================================

        available_variable_codes = [
            code
            for code in request.variable_codes
            if code in available_codes
        ]

        unavailable_variable_codes = [
            code
            for code in request.variable_codes
            if code not in available_codes
        ]

        # ==================================
        # 7. Complete discovery response
        # ==================================

        return SourceDiscoveryResponse(
            farm_id=location.farm_id,
            field_id=location.field_id,
            boundary_id=location.boundary_id,
            boundary_version=location.boundary_version,
            administrative_context=(
                location.administrative_context
            ),
            requested_variable_codes=(
                request.variable_codes
            ),
            requested_categories=request.categories,
            eligible_sources=eligible_sources,
            excluded_sources=excluded_sources,
            available_variable_codes=(
                available_variable_codes
            ),
            unavailable_variable_codes=(
                unavailable_variable_codes
            ),
        )