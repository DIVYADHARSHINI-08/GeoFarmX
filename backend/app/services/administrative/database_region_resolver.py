
"""
GeoFarmX database-backed administrative region resolver.

Uses eligible PostGIS administrative boundaries and
whole-field geometry coverage.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.administrative_boundary_repository import (
    AdministrativeBoundaryRepository,
)

from app.schemas.location import (
    AdministrativeContext,
    AdministrativeLevelSource,
    AdministrativeRegion,
    AdministrativeSource,
)


def build_level_source(
    candidate: dict,
) -> AdministrativeLevelSource:

    return AdministrativeLevelSource(
        admin_level=candidate["admin_level"],
        dataset_id=candidate["dataset_id"],
        source_id=candidate["source_id"],
        boundary_id=candidate["admin_boundary_id"],
        feature_code=candidate["feature_code"],
        provider=candidate["provider"],
        dataset_name=candidate["dataset_name"],
        version=candidate["bundle_version"],
        license=candidate["license_name"],
        source_url=candidate["metadata_url"],
        sha256=candidate["sha256"],
        is_synthetic=candidate["is_synthetic"],
    )


def build_context(
    *,
    status: str,
    selected: list[dict],
    candidate_count: int,
    reason: str | None = None,
) -> AdministrativeContext:
    """
    Build a location response containing only
    confirmed administrative ancestors.
    """

    region = None

    source = None

    resolved_level = None

    level_sources = []

    if selected:

        country = selected[0]

        deepest = selected[-1]

        state = (
            selected[1]["name"]
            if len(selected) >= 2
            else None
        )

        district = (
            selected[2]["name"]
            if len(selected) >= 3
            else None
        )

        region = AdministrativeRegion(
            country_code=country["country_code"],
            country=country["name"],
            state=state,
            district=district,
        )

        source = AdministrativeSource(
            provider=deepest["provider"],
            dataset_name=deepest["dataset_name"],
            version=deepest["bundle_version"],
            license=deepest["license_name"],
            source_url=deepest["metadata_url"],
            is_synthetic=deepest["is_synthetic"],
        )

        resolved_level = deepest["admin_level"]

        level_sources = [

            build_level_source(candidate)

            for candidate in selected
        ]

    return AdministrativeContext(
        status=status,
        region=region,
        source=source,
        candidate_count=candidate_count,
        resolved_level=resolved_level,
        reason=reason,
        level_sources=level_sources,
    )


def resolve_hierarchy(
    eligible_datasets: list[dict],
    candidates: list[dict],
) -> AdministrativeContext:
    """
    Resolve a unique country-state-district hierarchy.

    Never select a region based on largest overlap
    or centroid location alone.
    """

    if not eligible_datasets:

        return build_context(
            status="not_configured",
            selected=[],
            candidate_count=0,
            reason="no_eligible_datasets",
        )

    if not candidates:

        return build_context(
            status="unresolved",
            selected=[],
            candidate_count=0,
            reason="outside_available_coverage",
        )

    eligible_ids = {

        row["dataset_id"]

        for row in eligible_datasets
    }

    if any(
        row["dataset_id"] not in eligible_ids
        for row in candidates
    ):

        return build_context(
            status="unresolved",
            selected=[],
            candidate_count=0,
            reason="dataset_eligibility_changed",
        )

    selected = []

    for level in (0, 1, 2):

        matches = [

            candidate

            for candidate in candidates

            if candidate["admin_level"] == level
        ]

        if not matches:

            return build_context(
                status="unresolved",
                selected=selected,
                candidate_count=0,
                reason=(
                    f"missing_adm{level}_coverage"
                ),
            )

        if len(matches) > 1:

            return build_context(
                status="ambiguous",
                selected=selected,
                candidate_count=len(matches),
                reason=(
                    f"multiple_adm{level}_candidates"
                ),
            )

        candidate = matches[0]

        if not candidate["can_resolve"]:

            return build_context(
                status="unresolved",
                selected=selected,
                candidate_count=1,
                reason=(
                    f"restricted_adm{level}_feature"
                ),
            )

        if not candidate["covers_field"]:

            return build_context(
                status="unresolved",
                selected=selected,
                candidate_count=1,
                reason=(
                    f"incomplete_adm{level}_coverage"
                ),
            )

        if level == 0:

            if candidate["parent_boundary_id"] is not None:

                return build_context(
                    status="unresolved",
                    selected=[],
                    candidate_count=1,
                    reason="invalid_country_parent",
                )

        else:

            parent = selected[-1]

            country = selected[0]

            if (
                candidate["parent_boundary_id"]
                != parent["admin_boundary_id"]
            ):

                return build_context(
                    status="unresolved",
                    selected=selected,
                    candidate_count=1,
                    reason=(
                        f"adm{level}_parent_mismatch"
                    ),
                )

            same_hierarchy = (

                candidate["country_code"]
                == country["country_code"]

                and candidate["bundle_version"]
                == country["bundle_version"]

                and candidate["source_id"]
                == country["source_id"]

                and candidate["is_synthetic"]
                == country["is_synthetic"]
            )

            if not same_hierarchy:

                return build_context(
                    status="unresolved",
                    selected=selected,
                    candidate_count=1,
                    reason="dataset_hierarchy_mismatch",
                )

        selected.append(candidate)

    return build_context(
        status="resolved",
        selected=selected,
        candidate_count=1,
    )


class DatabaseAdministrativeRegionResolver:
    """Resolve administrative context from PostGIS."""

    def __init__(
        self,
        session: Session,
        *,
        allow_synthetic: bool = False,
    ) -> None:

        self.repository = (
            AdministrativeBoundaryRepository(
                session,
                allow_synthetic=allow_synthetic,
            )
        )

    def resolve(
        self,
        boundary_id: UUID,
    ) -> AdministrativeContext:

        eligible_datasets = (
            self.repository.list_eligible_datasets()
        )

        if not eligible_datasets:

            return resolve_hierarchy(
                eligible_datasets=[],
                candidates=[],
            )

        candidates = (
            self.repository.find_spatial_candidates(
                boundary_id
            )
        )

        return resolve_hierarchy(
            eligible_datasets=eligible_datasets,
            candidates=candidates,
        )
