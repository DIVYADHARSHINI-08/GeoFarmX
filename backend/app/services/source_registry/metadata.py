from enum import StrEnum
from typing import Annotated

import math
import re

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    model_validator,
)

NonEmptyString = Annotated[
    str,
    Field(min_length=1, max_length=250),
]

class SourceCategory(StrEnum):
    SATELLITE = "satellite"
    WEATHER = "weather"
    CLIMATE = "climate"
    SOIL = "soil"
    TERRAIN = "terrain"
    WATER = "water"
    CROP = "crop"
    ADMINISTRATIVE = "administrative"
    KNOWLEDGE = "knowledge"

class CoverageScope(StrEnum):
    GLOBAL = "global"
    COUNTRY = "country"
    REGIONAL = "regional"

class EvidenceType(StrEnum):
    FIELD_MEASUREMENT = "field_measurement"
    SATELLITE_ESTIMATE = "satellite_estimate"
    GRIDDED_MODEL = "gridded_model"
    REANALYSIS = "reanalysis"
    ADMINISTRATIVE_RECORD = "administrative_record"
    USER_PROVIDED = "user_provided"
    DERIVED_INDICATOR = "derived_indicator"
    MODEL_PREDICTION = "model_prediction"
    PUBLISHED_REFERENCE = "published_reference"

class AccessMethod(StrEnum):
    API = "api"
    DOWNLOAD = "download"
    WMS = "wms"
    WCS = "wcs"
    STAC = "stac"
    MANUAL = "manual"

class AccessStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"

class LicenseStatus(StrEnum):
    UNVERIFIED = "unverified"
    PERMITTED = "permitted"
    RESTRICTED = "restricted"

class RegistryStatus(StrEnum):
    CANDIDATE = "candidate"
    ACTIVE = "active"
    DISABLED = "disabled"

class VariableType(StrEnum):
    NUMERIC = "numeric"
    CATEGORICAL = "categorical"
    BOOLEAN = "boolean"
    TEXT = "text"

class ResolutionUnit(StrEnum):
    METRE = "m"
    KILOMETRE = "km"
    DEGREE = "degree"
    ARC_SECOND = "arc_second"

class RegistryModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        frozen=True,
    )

class SpatialExtent(RegistryModel):

    west: float = Field(
        ge=-180,
        le=180,
    )

    south: float = Field(
        ge=-90,
        le=90,
    )

    east: float = Field(
        ge=-180,
        le=180,
    )

    north: float = Field(
        ge=-90,
        le=90,
    )

    @model_validator(mode="after")
    def validate_extent(self):

        coordinates = (
            self.west,
            self.south,
            self.east,
            self.north,
        )

        if not all(
            math.isfinite(value)
            for value in coordinates
        ):
            raise ValueError(
                "Extent coordinates must be finite."
            )

        if self.west >= self.east:
            raise ValueError(
                "West must be less than east. "
                "Antimeridian-crossing extents "
                "are not yet supported."
            )

        if self.south >= self.north:
            raise ValueError(
                "South must be less than north."
            )

        return self

class GeographicCoverage(RegistryModel):

    scope: CoverageScope

    country_codes: tuple[str, ...] = ()

    extent: SpatialExtent | None = None

    description: str | None = Field(
        default=None,
        max_length=1000,
    )

    @model_validator(mode="after")
    def validate_coverage(self):

        for code in self.country_codes:

            if not re.fullmatch(
                r"[A-Z]{2}",
                code,
            ):
                raise ValueError(
                    "Country codes must use two "
                    "uppercase alphabetic characters."
                )

        if len(set(self.country_codes)) != len(
            self.country_codes
        ):
            raise ValueError(
                "Duplicate country codes "
                "are not allowed."
            )

        if self.scope == CoverageScope.GLOBAL:

            if self.country_codes:
                raise ValueError(
                    "Global coverage must not "
                    "restrict country codes."
                )

        elif self.scope == CoverageScope.COUNTRY:

            if not self.country_codes:
                raise ValueError(
                    "Country coverage requires "
                    "at least one country code."
                )

        elif self.scope == CoverageScope.REGIONAL:

            if (
                not self.country_codes
                and self.extent is None
            ):
                raise ValueError(
                    "Regional coverage requires "
                    "country codes or a spatial extent."
                )

        return self

class VariableMetadata(RegistryModel):

    code: str = Field(
        min_length=2,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    name: NonEmptyString

    variable_type: VariableType = (
        VariableType.NUMERIC
    )

    unit: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
    )

    description: str | None = Field(
        default=None,
        max_length=1000,
    )

    canonical_unit: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
    )

    evidence_type: EvidenceType | None = None

    @model_validator(mode="after")
    def validate_unit(self):

        if (
            self.variable_type
            == VariableType.NUMERIC
            and not self.unit
        ):
            raise ValueError(
                "Numeric variables require "
                "an explicit unit."
            )

        return self

class SpatialResolution(RegistryModel):

    value: float = Field(gt=0)

    unit: ResolutionUnit

    @model_validator(mode="after")
    def validate_resolution(self):

        if not math.isfinite(self.value):
            raise ValueError(
                "Spatial resolution must be finite."
            )

        return self

class SourceMetadata(RegistryModel):

    source_code: str = Field(
        min_length=3,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]*$",
    )

    provider: NonEmptyString

    dataset_name: NonEmptyString

    dataset_version: str | None = Field(
        default=None,
        max_length=100,
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    category: SourceCategory

    coverage: GeographicCoverage

    evidence_type: EvidenceType

    variables: tuple[VariableMetadata, ...] = Field(
        min_length=1,
    )

    spatial_resolution: (
        SpatialResolution | None
    ) = None

    temporal_resolution: str | None = Field(
        default=None,
        max_length=100,
    )

    update_frequency: str | None = Field(
        default=None,
        max_length=100,
    )

    access_method: AccessMethod

    access_url: HttpUrl | None = None

    documentation_url: HttpUrl | None = None

    access_status: AccessStatus = (
        AccessStatus.UNVERIFIED
    )

    license_status: LicenseStatus = (
        LicenseStatus.UNVERIFIED
    )

    license_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=250,
    )

    license_url: HttpUrl | None = None

    attribution: str | None = Field(
        default=None,
        max_length=1000,
    )

    limitations: tuple[str, ...] = ()

    status: RegistryStatus = (
        RegistryStatus.CANDIDATE
    )

    @model_validator(mode="after")
    def validate_metadata(self):

        variable_codes = [
            variable.code
            for variable in self.variables
        ]

        if len(set(variable_codes)) != len(
            variable_codes
        ):
            raise ValueError(
                "Variable codes must be unique "
                "within a source."
            )

        if self.access_url is not None:

            if (
                self.access_url.username is not None
                or self.access_url.password is not None
            ):
                raise ValueError(
                    "Access URLs must not contain "
                    "embedded credentials."
                )

            if (
                self.access_url.query is not None
                or self.access_url.fragment is not None
            ):
                raise ValueError(
                    "Store only the access base URL, "
                    "without query parameters or fragments."
                )

        if (
            self.license_status
            == LicenseStatus.PERMITTED
        ):
            if (
                not self.license_name
                or self.license_url is None
            ):
                raise ValueError(
                    "Permitted licensing requires "
                    "a licence name and reference URL."
                )

        if self.status == RegistryStatus.ACTIVE:

            if (
                self.access_status
                != AccessStatus.VERIFIED
            ):
                raise ValueError(
                    "Active sources require "
                    "verified access."
                )

            if (
                self.license_status
                != LicenseStatus.PERMITTED
            ):
                raise ValueError(
                    "Active sources require "
                    "permitted licensing."
                )

            if (
                self.access_method
                != AccessMethod.MANUAL
                and self.access_url is None
            ):
                raise ValueError(
                    "Active automated sources "
                    "require an access URL."
                )

        return self
