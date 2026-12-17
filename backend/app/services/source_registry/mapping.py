from datetime import datetime

from app.services.source_registry.metadata import (
    AccessStatus,
    CoverageScope,
    EvidenceType,
    LicenseStatus,
    RegistryStatus,
    ResolutionUnit,
    SourceCategory,
    SourceMetadata,
    VariableType,
)


class SourceMappingError(ValueError):
    """Metadata cannot be represented in the database."""


CATEGORY_MAPPING = {
    SourceCategory.WATER: "hydrology",
}


EVIDENCE_MAPPING = {
    EvidenceType.USER_PROVIDED: "user_reported",
    EvidenceType.PUBLISHED_REFERENCE: (
        "reference_knowledge"
    ),
}


ACCESS_STATUS_MAPPING = {
    AccessStatus.UNVERIFIED: "unknown",
    AccessStatus.VERIFIED: "available",
    AccessStatus.UNAVAILABLE: "unavailable",
}


LICENSE_STATUS_MAPPING = {
    LicenseStatus.UNVERIFIED: "unknown",
    LicenseStatus.PERMITTED: "permitted",
    LicenseStatus.RESTRICTED: "restricted",
}


def database_category(
    category: SourceCategory,
) -> str:

    return CATEGORY_MAPPING.get(
        category,
        category.value,
    )


def validate_timestamp(
    value: datetime | None,
    name: str,
) -> None:

    if value is None:
        return

    if (
        value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise SourceMappingError(
            f"{name} must be timezone-aware."
        )


def map_source_metadata(
    metadata: SourceMetadata,
    *,
    region_name: str | None = None,
    priority: int = 100,
    license_checked_at: datetime | None = None,
    last_verified_at: datetime | None = None,
) -> dict:

    if metadata.status != RegistryStatus.CANDIDATE:
        raise SourceMappingError(
            "Register sources as candidates first. "
            "Activation is a separate operation."
        )

    if type(priority) is not int or priority < 0:
        raise SourceMappingError(
            "Priority must be a non-negative integer."
        )

    if len(metadata.provider) > 200:
        raise SourceMappingError(
            "Provider name exceeds 200 characters."
        )

    if (
        metadata.license_name
        and len(metadata.license_name) > 150
    ):
        raise SourceMappingError(
            "License identifier exceeds 150 characters."
        )

    coverage = metadata.coverage

    if coverage.extent is not None:
        raise SourceMappingError(
            "Structured spatial extents cannot yet "
            "be persisted by the existing registry table."
        )

    if len(coverage.country_codes) > 1:
        raise SourceMappingError(
            "Each source record supports only one "
            "country code in the current database schema."
        )

    country_code = (
        coverage.country_codes[0]
        if coverage.country_codes
        else None
    )

    normalized_region = (
        region_name.strip()
        if region_name is not None
        else None
    )

    if coverage.scope == CoverageScope.REGIONAL:

        if not country_code:
            raise SourceMappingError(
                "Regional sources require a country code."
            )

        if not normalized_region:
            raise SourceMappingError(
                "Regional sources require a region name."
            )

        if len(normalized_region) > 150:
            raise SourceMappingError(
                "Region name exceeds 150 characters."
            )

    elif normalized_region is not None:

        raise SourceMappingError(
            "Region names are only supported "
            "for regional coverage."
        )

    validate_timestamp(
        license_checked_at,
        "license_checked_at",
    )

    validate_timestamp(
        last_verified_at,
        "last_verified_at",
    )

    if (
        metadata.license_status
        == LicenseStatus.PERMITTED
        and license_checked_at is None
    ):
        raise SourceMappingError(
            "Permitted licensing requires a recorded "
            "license verification timestamp."
        )

    if (
        metadata.access_status
        == AccessStatus.VERIFIED
        and last_verified_at is None
    ):
        raise SourceMappingError(
            "Verified access requires a recorded "
            "access verification timestamp."
        )

    native_resolution = None
    resolution_m = None

    if metadata.spatial_resolution is not None:

        resolution = metadata.spatial_resolution

        native_resolution = (
            f"{resolution.value:g} "
            f"{resolution.unit.value}"
        )

        if resolution.unit == ResolutionUnit.METRE:
            resolution_m = resolution.value

        elif (
            resolution.unit
            == ResolutionUnit.KILOMETRE
        ):
            resolution_m = resolution.value * 1000

    return {
        "code": metadata.source_code,
        "provider": metadata.provider,
        "dataset_name": metadata.dataset_name,
        "dataset_version": metadata.dataset_version,
        "category": database_category(
            metadata.category
        ),
        "description": metadata.description,
        "coverage_scope": coverage.scope.value,
        "country_code": country_code,
        "region_name": normalized_region,
        "coverage_description": coverage.description,
        "native_spatial_resolution": native_resolution,
        "spatial_resolution_m": resolution_m,
        "temporal_resolution": (
            metadata.temporal_resolution
        ),
        "update_frequency": metadata.update_frequency,
        "access_method": metadata.access_method.value,
        "endpoint_url": (
            str(metadata.access_url)
            if metadata.access_url is not None
            else None
        ),
        "documentation_url": (
            str(metadata.documentation_url)
            if metadata.documentation_url is not None
            else None
        ),
        "access_status": ACCESS_STATUS_MAPPING[
            metadata.access_status
        ],
        "license_identifier": metadata.license_name,
        "license_url": (
            str(metadata.license_url)
            if metadata.license_url is not None
            else None
        ),
        "license_status": LICENSE_STATUS_MAPPING[
            metadata.license_status
        ],
        "attribution": metadata.attribution,
        "license_checked_at": license_checked_at,
        "last_verified_at": last_verified_at,
        "quality_notes": (
            "\n".join(metadata.limitations)
            if metadata.limitations
            else None
        ),
        "priority": priority,
        "is_enabled": False,
    }


def map_source_variables(
    metadata: SourceMetadata,
) -> list[dict]:

    variables = []

    for variable in metadata.variables:

        effective_evidence = (
            variable.evidence_type
            or metadata.evidence_type
        )

        evidence_type = EVIDENCE_MAPPING.get(
            effective_evidence,
            effective_evidence.value,
        )

        if variable.variable_type == VariableType.BOOLEAN:
            raise SourceMappingError(
                "Boolean variables are not supported "
                "by the current database schema."
            )

        if len(variable.name) > 150:
            raise SourceMappingError(
                "Variable display name exceeds "
                "150 characters."
            )

        variables.append({
            "code": variable.code,
            "display_name": variable.name,
            "provider_variable_name": None,
            "native_unit": variable.unit,
            "canonical_unit": variable.canonical_unit,
            "data_kind": variable.variable_type.value,
            "evidence_type": evidence_type,
            "description": variable.description,
            "is_enabled": True,
        })

    return variables
