"""
GeoFarmX Global-to-Local Source Discovery schemas.

Represents agricultural data requirements,
dataset eligibility, geographic coverage,
variable matching and source provenance.

Discovery eligibility does not guarantee
provider-level spatial or temporal availability.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.schemas.location import AdministrativeContext


SourceCategory = Literal[
    "satellite",
    "weather",
    "climate",
    "soil",
    "terrain",
    "hydrology",
    "crop",
    "administrative",
    "knowledge",
    "field",
]


CoverageScope = Literal[
    "global",
    "country",
    "regional",
]


AccessMethod = Literal[
    "api",
    "stac",
    "gee",
    "download",
    "wms",
    "wcs",
    "webdav",
    "manual",
]


EvidenceType = Literal[
    "field_measurement",
    "satellite_estimate",
    "gridded_model",
    "reanalysis",
    "administrative_record",
    "user_reported",
    "derived_indicator",
    "model_prediction",
    "reference_knowledge",
]


DataKind = Literal[
    "numeric",
    "categorical",
    "text",
]


CoverageMatchStatus = Literal[
    "registry_scope_match",
    "outside_coverage",
    "unverified",
]


DiscoveryStatus = Literal[
    "eligible_candidate",
    "excluded",
]


ExclusionReason = Literal[
    "source_disabled",
    "access_not_verified",
    "license_not_permitted",
    "license_verification_missing",
    "outside_coverage",
    "coverage_unverified",
    "category_not_requested",
    "no_matching_variables",
]


VariableCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=1,
        max_length=100,
    ),
]


class SourceDiscoveryRequest(BaseModel):
    """
    Agricultural dataset discovery requirements.

    Geographic context must be resolved by
    the backend from the registered field.

    User-provided geographical assumptions
    are not accepted by this request.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    variable_codes: list[VariableCode] = Field(
        min_length=1,
        max_length=50,
    )

    categories: list[SourceCategory] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
    )

    @field_validator("variable_codes")
    @classmethod
    def validate_unique_variables(
        cls,
        values: list[str],
    ) -> list[str]:

        if len(values) != len(set(values)):

            raise ValueError(
                "Variable codes must be unique."
            )

        return values

    @field_validator("categories")
    @classmethod
    def validate_unique_categories(
        cls,
        values: list[str] | None,
    ) -> list[str] | None:

        if (
            values is not None
            and len(values) != len(set(values))
        ):

            raise ValueError(
                "Source categories must be unique."
            )

        return values


class DiscoveredVariable(BaseModel):
    """
    Agricultural variable matched against
    the Source Registry.
    """

    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
    )

    id: UUID

    code: VariableCode

    display_name: str

    provider_variable_name: str | None = None

    native_unit: str | None = None

    canonical_unit: str | None = None

    data_kind: DataKind

    evidence_type: EvidenceType


class DiscoveryCoverage(BaseModel):
    """
    Geographic eligibility based on
    registered coverage metadata.

    This does not prove actual provider-level
    coverage for the complete field.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    scope: CoverageScope

    country_code: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
    )

    region_name: str | None = None

    description: str | None = None

    match_status: CoverageMatchStatus


class DiscoveredSource(BaseModel):
    """
    Source Registry discovery result.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    source_id: UUID

    source_code: VariableCode

    provider: str

    dataset_name: str

    dataset_version: str | None = None

    category: SourceCategory

    coverage: DiscoveryCoverage

    access_method: AccessMethod

    license_identifier: str | None = None

    attribution: str | None = None

    native_spatial_resolution: str | None = None

    spatial_resolution_m: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    temporal_resolution: str | None = None

    priority: int = Field(
        default=0,
        ge=0,
    )

    matched_variables: list[DiscoveredVariable] = Field(
        default_factory=list,
    )

    missing_variable_codes: list[VariableCode] = Field(
        default_factory=list,
    )

    quality_notes: str | None = None

    status: DiscoveryStatus

    exclusion_reasons: list[ExclusionReason] = Field(
        default_factory=list,
    )

    requires_acquisition_check: Literal[True] = True


class SourceDiscoveryResponse(BaseModel):
    """
    Complete source discovery result for
    a registered agricultural field.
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

    administrative_context: AdministrativeContext

    requested_variable_codes: list[VariableCode]

    requested_categories: list[SourceCategory] | None = None

    eligible_sources: list[DiscoveredSource] = Field(
        default_factory=list,
    )

    excluded_sources: list[DiscoveredSource] = Field(
        default_factory=list,
    )

    available_variable_codes: list[VariableCode] = Field(
        default_factory=list,
    )

    unavailable_variable_codes: list[VariableCode] = Field(
        default_factory=list,
    )

    eligibility_method: Literal[
        "registry_metadata_filtering"
    ] = "registry_metadata_filtering"

    provider_availability_confirmed: Literal[
        False
    ] = False