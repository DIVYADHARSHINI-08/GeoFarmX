"""
Offline tests for the Open-Meteo acquisition adapter.

No external API requests are made by these tests.
"""

from datetime import timedelta

import httpx
import pytest

from pydantic import ValidationError

from app.services.acquisition.open_meteo import (
    OpenMeteoAdapter,
    WeatherForecastRequest,
    WeatherAcquisitionError,
)


def make_payload():

    return {
        "latitude": 13.08,
        "longitude": 80.27,
        "utc_offset_seconds": 0,
        "hourly_units": {
            "time": "unixtime",
            "temperature_2m": "\u00b0C",
            "relative_humidity_2m": "%",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
        "hourly": {
            "time": [
                1767225600 + index * 3600
                for index in range(24)
            ],
            "temperature_2m": [25.0] * 24,
            "relative_humidity_2m": [70.0] * 24,
            "precipitation": [0.5] * 24,
            "wind_speed_10m": [12.0] * 24,
        },
    }


def make_request():

    return WeatherForecastRequest(
        latitude=13.0827,
        longitude=80.2707,
        forecast_days=1,
    )


def fetch_payload(payload):

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json=payload,
        )
    )

    with httpx.Client(
        transport=transport
    ) as client:

        adapter = OpenMeteoAdapter(
            client,
            noncommercial_access_confirmed=True,
        )

        return adapter.fetch(
            make_request()
        )


def test_valid_weather_response():

    result = fetch_payload(
        make_payload()
    )

    assert len(result.observations) == 96

    assert result.provider == "Open-Meteo"

    assert result.timezone == "UTC"


def test_model_evidence_preserved():

    result = fetch_payload(
        make_payload()
    )

    assert all(
        observation.evidence_type
        == "model_prediction"
        for observation
        in result.observations
    )


def test_missing_values_preserved():

    payload = make_payload()

    payload["hourly"]["temperature_2m"][0] = None

    result = fetch_payload(
        payload
    )

    assert result.observations[0].missing

    assert result.observations[0].value is None


def test_precipitation_period():

    result = fetch_payload(
        make_payload()
    )

    observation = next(
        item
        for item in result.observations
        if item.variable_code == "precipitation"
    )

    assert (
        observation.valid_at
        - observation.period_start
    ) == timedelta(hours=1)


def test_grid_coordinates_preserved():

    result = fetch_payload(
        make_payload()
    )

    assert result.requested_latitude == 13.0827

    assert result.provider_latitude == 13.08


def test_invalid_unit_rejected():

    payload = make_payload()

    payload["hourly_units"]["temperature_2m"] = "K"

    with pytest.raises(
        WeatherAcquisitionError
    ):

        fetch_payload(payload)


def test_mismatched_value_count_rejected():

    payload = make_payload()

    payload["hourly"]["temperature_2m"].pop()

    with pytest.raises(
        WeatherAcquisitionError
    ):

        fetch_payload(payload)


def test_invalid_humidity_rejected():

    payload = make_payload()

    payload["hourly"]["relative_humidity_2m"][0] = 110

    with pytest.raises(
        WeatherAcquisitionError
    ):

        fetch_payload(payload)


def test_negative_precipitation_rejected():

    payload = make_payload()

    payload["hourly"]["precipitation"][0] = -1

    with pytest.raises(
        WeatherAcquisitionError
    ):

        fetch_payload(payload)


def test_invalid_coordinates_rejected():

    with pytest.raises(ValidationError):

        WeatherForecastRequest(
            latitude=100,
            longitude=80,
        )


def test_access_confirmation_required():

    def unexpected_request(request):

        pytest.fail(
            "No provider request should occur."
        )

    transport = httpx.MockTransport(
        unexpected_request
    )

    with httpx.Client(
        transport=transport
    ) as client:

        adapter = OpenMeteoAdapter(client)

        with pytest.raises(
            WeatherAcquisitionError
        ):

            adapter.fetch(
                make_request()
            )


def test_rate_limit_not_retried():

    calls = []

    def handler(request):

        calls.append(request)

        return httpx.Response(
            429,
            json={
                "error": True,
            },
        )

    transport = httpx.MockTransport(
        handler
    )

    with httpx.Client(
        transport=transport
    ) as client:

        adapter = OpenMeteoAdapter(
            client,
            noncommercial_access_confirmed=True,
        )

        with pytest.raises(
            WeatherAcquisitionError
        ):

            adapter.fetch(
                make_request()
            )

    assert len(calls) == 1


def test_invalid_json_rejected():

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content=b"invalid JSON",
        )
    )

    with httpx.Client(
        transport=transport
    ) as client:

        adapter = OpenMeteoAdapter(
            client,
            noncommercial_access_confirmed=True,
        )

        with pytest.raises(
            WeatherAcquisitionError
        ):

            adapter.fetch(
                make_request()
            )