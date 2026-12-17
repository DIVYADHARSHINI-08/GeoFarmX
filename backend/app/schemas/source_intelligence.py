from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.schemas.source_discovery import (
    SourceDiscoveryRequest,
)

from app.schemas.source_ranking import (
    SourceRankingRequest,
    SourceRankingResponse,
)

from app.services.acquisition.open_meteo import (
    WeatherVariable,
)


class RankedDiscoveryRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    discovery: SourceDiscoveryRequest

    ranking: SourceRankingRequest = Field(
        default_factory=SourceRankingRequest,
    )


class CatalogueSourceResponse(BaseModel):

    source_id: UUID

    source_code: str

    provider: str

    dataset_name: str

    category: str

    coverage_scope: str

    variable_codes: list[str]


class WeatherAcquisitionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    forecast_days: int = Field(
        default=1,
        ge=1,
        le=3,
    )

    variables: list[WeatherVariable] = Field(
        default_factory=lambda: [
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
        ],
        min_length=1,
        max_length=4,
    )

    provider_coordinate_sharing_confirmed: Literal[True]

    @field_validator("variables")
    @classmethod
    def unique_variables(cls, values):

        if len(values) != len(set(values)):

            raise ValueError(
                "Weather variables must be unique."
            )

        return values


class AcquisitionResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    field_boundary_id: UUID

    source_code_snapshot: str

    provider_snapshot: str

    status: str

    started_at: datetime | None = None

    finished_at: datetime | None = None

    payload_sha256: str | None = None

    error_code: str | None = None


class EnvironmentalObservationResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID

    variable_code_snapshot: str

    numeric_value: float | None = None

    unit: str | None = None

    native_unit: str | None = None

    value_status: str

    missing_reason: str | None = None

    evidence_type: str

    temporal_kind: str

    valid_from: datetime | None = None

    valid_to: datetime | None = None

    issued_at: datetime | None = None

    spatial_support: str

    quality_status: str

    uncertainty_note: str | None = None
