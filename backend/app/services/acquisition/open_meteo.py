"""
GeoFarmX Open-Meteo Weather Forecast adapter.

Acquires hourly model-derived weather information
using the official Open-Meteo Forecast API.

Preserves units, temporal semantics, provider
coordinates and acquisition provenance.

This adapter does not activate source registry
records or persist environmental observations.
"""

import json
import math
import time

from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
)

OPEN_METEO_DOCUMENTATION = (
    "https://open-meteo.com/en/docs"
)

MAX_RESPONSE_BYTES = 1024 * 1024

REQUEST_TIMEOUT_SECONDS = 10.0


WeatherVariable = Literal[
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
]


EXPECTED_UNITS = {
    "temperature_2m": "\u00b0C",
    "relative_humidity_2m": "%",
    "precipitation": "mm",
    "wind_speed_10m": "km/h",
}


class WeatherAcquisitionError(RuntimeError):
    """Weather provider acquisition failure."""


class WeatherForecastRequest(BaseModel):
    """
    Controlled weather forecast request.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    latitude: float = Field(
        ge=-90,
        le=90,
        allow_inf_nan=False,
    )

    longitude: float = Field(
        ge=-180,
        le=180,
        allow_inf_nan=False,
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

    @field_validator("variables")
    @classmethod
    def validate_unique_variables(
        cls,
        values,
    ):

        if len(values) != len(set(values)):

            raise ValueError(
                "Weather variables must be unique."
            )

        return values


class WeatherObservation(BaseModel):
    """
    One hourly model-derived weather value.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    variable_code: WeatherVariable

    value: float | None = Field(
        default=None,
        allow_inf_nan=False,
    )

    native_unit: str

    valid_at: datetime

    period_start: datetime | None = None

    missing: bool

    evidence_type: Literal[
        "model_prediction"
    ] = "model_prediction"


class WeatherForecastBatch(BaseModel):
    """
    Validated provider forecast response.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    source_code: Literal[
        "open_meteo_forecast"
    ] = "open_meteo_forecast"

    provider: Literal[
        "Open-Meteo"
    ] = "Open-Meteo"

    dataset_name: str = "Weather Forecast API"

    source_url: str = OPEN_METEO_DOCUMENTATION

    license_identifier: Literal[
        "CC-BY-4.0"
    ] = "CC-BY-4.0"

    attribution: str = "Weather data by Open-Meteo"

    requested_latitude: float

    requested_longitude: float

    provider_latitude: float

    provider_longitude: float

    acquired_at: datetime

    timezone: Literal["UTC"] = "UTC"

    forecast_days: int

    spatial_method: Literal[
        "point_based_provider_selection"
    ] = "point_based_provider_selection"

    observations: list[WeatherObservation]


class OpenMeteoAdapter:
    """
    Controlled acquisition from the free
    Open-Meteo non-commercial API.
    """

    def __init__(
        self,
        client: httpx.Client,
        *,
        noncommercial_access_confirmed: bool = False,
    ):

        self.client = client

        self.noncommercial_access_confirmed = (
            noncommercial_access_confirmed
        )

    def fetch(
        self,
        request: WeatherForecastRequest,
    ) -> WeatherForecastBatch:

        if not self.noncommercial_access_confirmed:

            raise WeatherAcquisitionError(
                "Non-commercial API access must "
                "be confirmed before acquisition."
            )

        parameters = {
            "latitude": request.latitude,
            "longitude": request.longitude,
            "hourly": ",".join(
                request.variables
            ),
            "forecast_days": request.forecast_days,
            "timezone": "UTC",
            "timeformat": "unixtime",
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "precipitation_unit": "mm",
        }

        payload = self._request_payload(
            parameters
        )

        acquired_at = datetime.now(
            timezone.utc
        )

        return self._parse_payload(
            payload,
            request,
            acquired_at,
        )

    def _request_payload(
        self,
        parameters: dict,
    ) -> dict:

        for attempt in range(2):

            try:

                with self.client.stream(
                    "GET",
                    OPEN_METEO_URL,
                    params=parameters,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                    follow_redirects=False,
                ) as response:

                    response.raise_for_status()

                    data = bytearray()

                    for chunk in response.iter_bytes():

                        data.extend(chunk)

                        if len(data) > MAX_RESPONSE_BYTES:

                            raise WeatherAcquisitionError(
                                "Provider response exceeds "
                                "the permitted size."
                            )

                try:

                    payload = json.loads(data)

                except (
                    ValueError,
                    UnicodeError,
                ):

                    raise WeatherAcquisitionError(
                        "Provider returned invalid JSON."
                    ) from None

                if not isinstance(payload, dict):

                    raise WeatherAcquisitionError(
                        "Unexpected provider response format."
                    )

                return payload

            except httpx.HTTPStatusError as error:

                status = error.response.status_code

                if status == 429:

                    raise WeatherAcquisitionError(
                        "Provider rate limit reached. "
                        "Acquisition stopped."
                    ) from None

                if (
                    attempt == 0
                    and status in {502, 503, 504}
                ):

                    time.sleep(0.5)

                    continue

                raise WeatherAcquisitionError(
                    f"Provider HTTP error: {status}."
                ) from None

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
            ):

                if attempt == 0:

                    time.sleep(0.5)

                    continue

                raise WeatherAcquisitionError(
                    "Weather provider connection failed."
                ) from None

            except httpx.RequestError:

                raise WeatherAcquisitionError(
                    "Weather provider request failed."
                ) from None

        raise WeatherAcquisitionError(
            "Weather acquisition failed."
        )

    def _parse_payload(
        self,
        payload: dict,
        request: WeatherForecastRequest,
        acquired_at: datetime,
    ) -> WeatherForecastBatch:

        if payload.get("error"):

            raise WeatherAcquisitionError(
                "Provider reported an acquisition error."
            )

        if payload.get("utc_offset_seconds") != 0:

            raise WeatherAcquisitionError(
                "Unexpected provider timezone."
            )

        hourly = payload.get("hourly")

        units = payload.get("hourly_units")

        if (
            not isinstance(hourly, dict)
            or not isinstance(units, dict)
        ):

            raise WeatherAcquisitionError(
                "Hourly data or units are missing."
            )

        timestamps = hourly.get("time")

        if (
            not isinstance(timestamps, list)
            or len(timestamps)
            != request.forecast_days * 24
        ):

            raise WeatherAcquisitionError(
                "Unexpected hourly forecast length."
            )

        if units.get("time") != "unixtime":

            raise WeatherAcquisitionError(
                "Unexpected timestamp format."
            )

        if any(
            type(value) is not int
            or value % 3600 != 0
            for value in timestamps
        ):

            raise WeatherAcquisitionError(
                "Invalid hourly forecast timestamps."
            )

        if any(
            current - previous != 3600
            for previous, current in zip(
                timestamps,
                timestamps[1:],
            )
        ):

            raise WeatherAcquisitionError(
                "Forecast timestamps are not consecutive."
            )

        provider_latitude = self._coordinate(
            payload.get("latitude"),
            minimum=-90,
            maximum=90,
        )

        provider_longitude = self._coordinate(
            payload.get("longitude"),
            minimum=-180,
            maximum=180,
        )

        observations = []

        for variable in request.variables:

            actual_unit = units.get(variable)

            if actual_unit != EXPECTED_UNITS[variable]:

                raise WeatherAcquisitionError(
                    f"Unexpected unit for {variable}."
                )

            values = hourly.get(variable)

            if (
                not isinstance(values, list)
                or len(values) != len(timestamps)
            ):

                raise WeatherAcquisitionError(
                    f"Invalid value count for {variable}."
                )

            for timestamp, value in zip(
                timestamps,
                values,
            ):

                if value is not None:

                    if (
                        type(value) not in (int, float)
                        or not math.isfinite(value)
                    ):

                        raise WeatherAcquisitionError(
                            f"Invalid value for {variable}."
                        )

                    if (
                        variable == "relative_humidity_2m"
                        and not 0 <= value <= 100
                    ):

                        raise WeatherAcquisitionError(
                            "Relative humidity is out of range."
                        )

                    if (
                        variable in {
                            "precipitation",
                            "wind_speed_10m",
                        }
                        and value < 0
                    ):

                        raise WeatherAcquisitionError(
                            f"Negative value for {variable}."
                        )

                try:

                    valid_at = datetime.fromtimestamp(
                        timestamp,
                        timezone.utc,
                    )

                except (
                    ValueError,
                    OverflowError,
                    OSError,
                ):

                    raise WeatherAcquisitionError(
                        "Forecast timestamp is out of range."
                    ) from None

                period_start = None

                if variable == "precipitation":

                    period_start = (
                        valid_at
                        - timedelta(hours=1)
                    )

                observations.append(
                    WeatherObservation(
                        variable_code=variable,
                        value=value,
                        native_unit=actual_unit,
                        valid_at=valid_at,
                        period_start=period_start,
                        missing=value is None,
                    )
                )

        return WeatherForecastBatch(
            requested_latitude=request.latitude,
            requested_longitude=request.longitude,
            provider_latitude=provider_latitude,
            provider_longitude=provider_longitude,
            acquired_at=acquired_at,
            forecast_days=request.forecast_days,
            observations=observations,
        )

    @staticmethod
    def _coordinate(
        value,
        *,
        minimum,
        maximum,
    ) -> float:

        if (
            type(value) not in (float, int)
            or not math.isfinite(value)
            or not minimum <= value <= maximum
        ):

            raise WeatherAcquisitionError(
                "Invalid provider coordinates."
            )

        return float(value)