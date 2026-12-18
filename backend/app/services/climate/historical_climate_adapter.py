"""Governed acquisition of ERA5 and ERA5-Land climate data."""

import hashlib
import json
import math

from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import (
    Request,
    HTTPRedirectHandler,
    build_opener,
)
from urllib.error import HTTPError, URLError


ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"

SOURCE_PROVIDER = "ECMWF / Copernicus Climate Change Service"

ACCESS_PROVIDER = "Open-Meteo"

ADAPTER_VERSION = "historical_climate_adapter_v1"

MAX_REQUEST_DAYS = 366

MAX_RESPONSE_BYTES = 2_000_000

REQUEST_TIMEOUT_SECONDS = 90

MINIMUM_DATE = date(1950, 1, 1)

TIMEZONE_OFFSETS = {
    "Asia/Kolkata": 19800,
    "UTC": 0,
}

MODEL_CONFIGURATIONS = {

    "era5_land": {

        "resolution_degrees": 0.1,

        "variables": {

            "temperature_2m_min": "\u00b0C",

            "temperature_2m_max": "\u00b0C",

            "temperature_2m_mean": "\u00b0C",

        },

    },

    "era5": {

        "resolution_degrees": 0.25,

        "variables": {

            "rain_sum": "mm",

            "precipitation_sum": "mm",

            "shortwave_radiation_sum": "MJ/m\u00b2",

            "wind_speed_10m_max": "km/h",

        },

    },

}


class ClimateAdapterError(RuntimeError):

    """Historical climate retrieval or validation failure."""


class NoRedirectHandler(HTTPRedirectHandler):

    def redirect_request(
        self,
        req,
        fp,
        code,
        msg,
        headers,
        newurl,
    ):

        return None


def require(condition, message):

    if not condition:

        raise ClimateAdapterError(message)


def finite_number(value):

    return (

        isinstance(value, (int, float))

        and not isinstance(value, bool)

        and math.isfinite(value)

    )


def validate_request(
    latitude,
    longitude,
    start_date,
    end_date,
    timezone_name,
    coordinate_sharing_confirmed,
):

    require(

        coordinate_sharing_confirmed is True,

        "Coordinate sharing consent is required.",

    )

    require(

        finite_number(latitude)

        and -90 <= latitude <= 90,

        "Invalid latitude.",

    )

    require(

        finite_number(longitude)

        and -180 <= longitude <= 180,

        "Invalid longitude.",

    )

    require(

        type(start_date) is date

        and type(end_date) is date,

        "Dates must be date objects.",

    )

    require(

        start_date >= MINIMUM_DATE,

        "Requested dates precede ERA5-Land coverage.",

    )

    require(

        start_date <= end_date,

        "Invalid historical date range.",

    )

    require(

        end_date < datetime.now(
            timezone.utc
        ).date(),

        "Historical date range includes current or future dates.",

    )

    number_of_days = (
        end_date - start_date
    ).days + 1

    require(

        number_of_days <= MAX_REQUEST_DAYS,

        "Historical request exceeds maximum date range.",

    )

    require(

        timezone_name in TIMEZONE_OFFSETS,

        "Unsupported timezone.",

    )

    return [

        (
            start_date + timedelta(days=index)
        ).isoformat()

        for index in range(number_of_days)

    ]


def fetch_payload(url):

    request = Request(

        url,

        headers={

            "User-Agent": "GeoFarmX-Climate/1.0",

            "Accept": "application/json",

        },

    )

    opener = build_opener(
        NoRedirectHandler()
    )

    try:

        with opener.open(

            request,

            timeout=REQUEST_TIMEOUT_SECONDS,

        ) as response:

            require(

                response.status == 200,

                "Unexpected climate provider response status.",

            )

            payload = response.read(
                MAX_RESPONSE_BYTES + 1
            )

    except HTTPError as exc:

        raise ClimateAdapterError(

            f"Climate provider HTTP error: {exc.code}."

        ) from None

    except (URLError, TimeoutError, OSError):

        raise ClimateAdapterError(

            "Unable to connect to historical climate provider."

        ) from None

    require(

        len(payload) <= MAX_RESPONSE_BYTES,

        "Climate response exceeds maximum size.",

    )

    return payload


def validate_climate_response(
    raw_payload,
    model,
    expected_dates,
    timezone_name,
):

    require(

        model in MODEL_CONFIGURATIONS,

        "Unsupported climate model.",

    )

    require(

        isinstance(raw_payload, bytes),

        "Invalid climate payload type.",

    )

    require(

        len(raw_payload) <= MAX_RESPONSE_BYTES,

        "Climate response exceeds maximum size.",

    )

    require(

        timezone_name in TIMEZONE_OFFSETS,

        "Unsupported timezone.",

    )

    require(

        bool(expected_dates),

        "Expected dates must not be empty.",

    )

    try:

        raw_json = raw_payload.decode("utf-8")

        payload = json.loads(raw_json)

    except (UnicodeDecodeError, ValueError):

        raise ClimateAdapterError(

            "Invalid climate provider JSON response."

        ) from None

    require(

        isinstance(payload, dict),

        "Invalid climate response structure.",

    )

    require(

        not payload.get("error"),

        "Climate provider returned an error.",

    )

    require(

        finite_number(payload.get("latitude"))

        and -90 <= payload["latitude"] <= 90,

        "Missing or invalid returned latitude.",

    )

    require(

        finite_number(payload.get("longitude"))

        and -180 <= payload["longitude"] <= 180,

        "Missing or invalid returned longitude.",

    )

    require(

        payload.get("utc_offset_seconds")

        == TIMEZONE_OFFSETS[timezone_name],

        "Unexpected climate timezone offset.",

    )

    daily = payload.get("daily")

    units = payload.get("daily_units")

    require(

        isinstance(daily, dict),

        "Daily climate data is missing.",

    )

    require(

        isinstance(units, dict),

        "Daily climate units are missing.",

    )

    require(

        daily.get("time") == expected_dates,

        "Climate dates are incomplete or unordered.",

    )

    configuration = MODEL_CONFIGURATIONS[model]

    quality = {}

    normalized = {

        "time": list(expected_dates),

    }

    total_valid = 0

    total_values = 0

    for variable, expected_unit in (

        configuration["variables"].items()

    ):

        require(

            units.get(variable) == expected_unit,

            f"Unexpected unit for {variable}.",

        )

        values = daily.get(variable)

        require(

            isinstance(values, list),

            f"Climate variable missing: {variable}.",

        )

        require(

            len(values) == len(expected_dates),

            f"Record count mismatch for {variable}.",

        )

        valid_count = 0

        missing_count = 0

        for value in values:

            if value is None:

                missing_count += 1

                continue

            require(

                finite_number(value),

                f"Invalid numeric value for {variable}.",

            )

            if not variable.startswith(
                "temperature_"
            ):

                require(

                    value >= 0,

                    f"Negative climate value for {variable}.",

                )

            valid_count += 1

        total_valid += valid_count

        total_values += len(values)

        normalized[variable] = list(values)

        quality[variable] = {

            "unit": expected_unit,

            "expected_count": len(expected_dates),

            "valid_count": valid_count,

            "missing_count": missing_count,

            "valid_fraction": (
                valid_count / len(expected_dates)
            ),

        }

    if model == "era5_land":

        for low, average, high in zip(

            normalized["temperature_2m_min"],

            normalized["temperature_2m_mean"],

            normalized["temperature_2m_max"],

        ):

            if low is not None and average is not None:

                require(

                    low <= average,

                    "Minimum temperature exceeds mean.",

                )

            if average is not None and high is not None:

                require(

                    average <= high,

                    "Mean temperature exceeds maximum.",

                )

            if low is not None and high is not None:

                require(

                    low <= high,

                    "Minimum temperature exceeds maximum.",

                )

    if model == "era5":

        for rainfall, precipitation in zip(

            normalized["rain_sum"],

            normalized["precipitation_sum"],

        ):

            if rainfall is None or precipitation is None:

                continue

            require(

                rainfall <= precipitation + 0.11,

                "Rainfall exceeds total precipitation.",

            )

    if total_valid == 0:

        status = "no_data"

    elif total_valid < total_values:

        status = "partial"

    else:

        status = "complete"

    return {

        "model": model,

        "status": status,

        "daily": normalized,

        "quality": quality,

        "units": dict(configuration["variables"]),

        "valid_value_count": total_valid,

        "expected_value_count": total_values,

        "provenance": {

            "provider": SOURCE_PROVIDER,

            "access_provider": ACCESS_PROVIDER,

            "endpoint": ENDPOINT,

            "requested_model": model,

            "model_verification": "explicit_request_parameter",

            "nominal_resolution_degrees": (

                configuration["resolution_degrees"]

            ),

            "returned_latitude": payload["latitude"],

            "returned_longitude": payload["longitude"],

            "returned_elevation_m": payload.get(
                "elevation"
            ),

            "timezone": timezone_name,

            "utc_offset_seconds": (

                payload["utc_offset_seconds"]

            ),

            "payload_sha256": hashlib.sha256(

                raw_payload

            ).hexdigest(),

            "payload_size_bytes": len(raw_payload),

            "evidence_type": "reanalysis",

            "temporal_resolution": "daily",

            "spatial_support": "grid_cell",

            "statistical_elevation_downscaling": False,

            "adapter_version": ADAPTER_VERSION,

            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "attribution": (

                "Copernicus Climate Change Service / "

                "ECMWF via Open-Meteo"

            ),

        },

        # Internal source response for later persistence.
        # It must not be exposed directly by a public API.

        "raw_json": raw_json,

    }


def acquire_historical_climate(

    latitude,

    longitude,

    start_date,

    end_date,

    *,

    timezone_name="Asia/Kolkata",

    coordinate_sharing_confirmed=False,

    fetcher=None,

):

    expected_dates = validate_request(

        latitude,

        longitude,

        start_date,

        end_date,

        timezone_name,

        coordinate_sharing_confirmed,

    )

    if fetcher is None:

        fetcher = fetch_payload

    results = {}

    for model, configuration in (

        MODEL_CONFIGURATIONS.items()

    ):

        parameters = {

            "latitude": latitude,

            "longitude": longitude,

            "start_date": start_date.isoformat(),

            "end_date": end_date.isoformat(),

            "daily": ",".join(

                configuration["variables"]

            ),

            "models": model,

            "timezone": timezone_name,

            "temperature_unit": "celsius",

            "precipitation_unit": "mm",

            "wind_speed_unit": "kmh",

            "elevation": "nan",

        }

        url = (

            ENDPOINT

            + "?"

            + urlencode(parameters)

        )

        raw_payload = fetcher(url)

        result = validate_climate_response(

            raw_payload,

            model,

            expected_dates,

            timezone_name,

        )

        results[model] = result

    statuses = [

        item["status"]

        for item in results.values()

    ]

    if all(

        status == "complete"

        for status in statuses

    ):

        combined_status = "complete"

    elif all(

        status == "no_data"

        for status in statuses

    ):

        combined_status = "no_data"

    else:

        combined_status = "partial"

    return {

        "status": combined_status,

        "adapter_version": ADAPTER_VERSION,

        "requested_latitude": latitude,

        "requested_longitude": longitude,

        "start_date": start_date.isoformat(),

        "end_date": end_date.isoformat(),

        "expected_days": len(expected_dates),

        "timezone": timezone_name,

        "models": results,

        "quality_flags": [

            "reanalysis_estimates",

            "not_direct_field_measurements",

            "mixed_native_spatial_resolutions",

            "explicit_model_selection",

            "statistical_downscaling_disabled",

        ],

    }
