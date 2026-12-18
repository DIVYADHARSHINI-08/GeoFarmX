import hashlib
import json

from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest

from app.services.climate.historical_climate_adapter import (
    ClimateAdapterError,
    MAX_RESPONSE_BYTES,
    MODEL_CONFIGURATIONS,
    acquire_historical_climate,
    validate_climate_response,
)


DATES = [

    "2025-07-01",

    "2025-07-02",

    "2025-07-03",

]


def make_payload(model):

    variables = MODEL_CONFIGURATIONS[
        model
    ]["variables"]

    daily = {

        "time": list(DATES),

    }

    if model == "era5_land":

        daily.update({

            "temperature_2m_min": [20, 21, 22],

            "temperature_2m_mean": [25, 26, 27],

            "temperature_2m_max": [30, 31, 32],

        })

    else:

        daily.update({

            "rain_sum": [0, 2, 5],

            "precipitation_sum": [0, 2, 5],

            "shortwave_radiation_sum": [15, 20, 18],

            "wind_speed_10m_max": [10, 12, 14],

        })

    return {

        "latitude": 10.5,

        "longitude": 77.5,

        "elevation": 300,

        "utc_offset_seconds": 19800,

        "daily_units": dict(variables),

        "daily": daily,

    }


def encode(payload):

    return json.dumps(
        payload
    ).encode("utf-8")


def validate(payload, model="era5_land"):

    return validate_climate_response(

        encode(payload),

        model,

        DATES,

        "Asia/Kolkata",

    )


def fake_fetcher(url):

    parameters = parse_qs(

        urlparse(url).query

    )

    model = parameters["models"][0]

    return encode(

        make_payload(model)

    )


def acquire(**overrides):

    arguments = {

        "latitude": 10.5,

        "longitude": 77.5,

        "start_date": date(2025, 7, 1),

        "end_date": date(2025, 7, 3),

        "coordinate_sharing_confirmed": True,

        "fetcher": fake_fetcher,

    }

    arguments.update(overrides)

    return acquire_historical_climate(

        **arguments

    )


def test_complete_acquisition():

    result = acquire()

    assert result["status"] == "complete"

    assert result["expected_days"] == 3

    assert set(result["models"]) == {

        "era5",

        "era5_land",

    }


def test_explicit_model_selection():

    calls = []

    def fetch(url):

        calls.append(

            parse_qs(urlparse(url).query)

        )

        return fake_fetcher(url)

    acquire(fetcher=fetch)

    assert len(calls) == 2

    assert {

        call["models"][0]

        for call in calls

    } == {"era5", "era5_land"}

    assert all(

        call["elevation"] == ["nan"]

        for call in calls

    )


def test_consent_required():

    def forbidden_fetch(url):

        pytest.fail("Network must not be called.")

    with pytest.raises(

        ClimateAdapterError,

        match="consent",

    ):

        acquire(

            coordinate_sharing_confirmed=False,

            fetcher=forbidden_fetch,

        )


@pytest.mark.parametrize(

    "latitude,longitude",

    [

        (91, 77),

        (-91, 77),

        (10, 181),

        (10, -181),

        (float("nan"), 77),

    ],

)

def test_invalid_coordinates(latitude, longitude):

    with pytest.raises(ClimateAdapterError):

        acquire(

            latitude=latitude,

            longitude=longitude,

        )


def test_reversed_date_range():

    with pytest.raises(ClimateAdapterError):

        acquire(

            start_date=date(2025, 8, 1),

            end_date=date(2025, 7, 1),

        )


def test_excessive_date_range():

    with pytest.raises(ClimateAdapterError):

        acquire(

            start_date=date(2024, 1, 1),

            end_date=date(2025, 7, 1),

        )


def test_historical_coverage_limit():

    with pytest.raises(ClimateAdapterError):

        acquire(

            start_date=date(1949, 12, 1),

        )


def test_future_dates_rejected():

    with pytest.raises(ClimateAdapterError):

        acquire(

            end_date=date(9999, 1, 1),

        )


def test_unsupported_timezone():

    with pytest.raises(ClimateAdapterError):

        acquire(timezone_name="Invalid/Timezone")


def test_missing_date_rejected():

    payload = make_payload("era5_land")

    payload["daily"]["time"] = DATES[:2]

    with pytest.raises(ClimateAdapterError):

        validate(payload)


def test_invalid_unit_rejected():

    payload = make_payload("era5_land")

    payload["daily_units"][

        "temperature_2m_min"

    ] = "kelvin"

    with pytest.raises(ClimateAdapterError):

        validate(payload)


def test_legitimate_zero_rainfall_preserved():

    result = validate(

        make_payload("era5"),

        "era5",

    )

    assert result["daily"]["rain_sum"][0] == 0

    assert result["quality"]["rain_sum"][

        "valid_count"

    ] == 3


def test_missing_values_preserved():

    payload = make_payload("era5")

    payload["daily"]["rain_sum"][1] = None

    result = validate(payload, "era5")

    assert result["status"] == "partial"

    assert result["daily"]["rain_sum"][1] is None

    assert result["quality"]["rain_sum"][

        "missing_count"

    ] == 1


def test_all_values_missing():

    payload = make_payload("era5")

    for variable in MODEL_CONFIGURATIONS[

        "era5"

    ]["variables"]:

        payload["daily"][variable] = [

            None,

            None,

            None,

        ]

    result = validate(payload, "era5")

    assert result["status"] == "no_data"


def test_temperature_ordering():

    payload = make_payload("era5_land")

    payload["daily"][

        "temperature_2m_min"

    ][0] = 40

    with pytest.raises(ClimateAdapterError):

        validate(payload)


def test_negative_temperature_preserved():

    payload = make_payload("era5_land")

    payload["daily"][

        "temperature_2m_min"

    ][0] = -5

    result = validate(payload)

    assert result["daily"][

        "temperature_2m_min"

    ][0] == -5


def test_negative_rainfall_rejected():

    payload = make_payload("era5")

    payload["daily"]["rain_sum"][0] = -1

    with pytest.raises(ClimateAdapterError):

        validate(payload, "era5")


def test_precipitation_consistency():

    payload = make_payload("era5")

    payload["daily"]["rain_sum"][0] = 10

    with pytest.raises(ClimateAdapterError):

        validate(payload, "era5")


def test_nonfinite_values_rejected():

    payload = make_payload("era5_land")

    payload["daily"][

        "temperature_2m_mean"

    ][0] = float("nan")

    with pytest.raises(ClimateAdapterError):

        validate(payload)


def test_invalid_timezone_offset():

    payload = make_payload("era5_land")

    payload["utc_offset_seconds"] = 0

    with pytest.raises(ClimateAdapterError):

        validate(payload)


def test_array_length_mismatch():

    payload = make_payload("era5")

    payload["daily"]["rain_sum"] = [1, 2]

    with pytest.raises(ClimateAdapterError):

        validate(payload, "era5")


def test_payload_checksum_preserved():

    raw_payload = encode(

        make_payload("era5_land")

    )

    result = validate_climate_response(

        raw_payload,

        "era5_land",

        DATES,

        "Asia/Kolkata",

    )

    assert result["provenance"][

        "payload_sha256"

    ] == hashlib.sha256(

        raw_payload

    ).hexdigest()

    assert result["raw_json"].encode(

        "utf-8"

    ) == raw_payload


def test_native_resolution_preserved():

    result = acquire()

    assert result["models"]["era5_land"][

        "provenance"

    ]["nominal_resolution_degrees"] == 0.1

    assert result["models"]["era5"][

        "provenance"

    ]["nominal_resolution_degrees"] == 0.25


def test_invalid_json_rejected():

    with pytest.raises(ClimateAdapterError):

        validate_climate_response(

            b"invalid-json",

            "era5",

            DATES,

            "Asia/Kolkata",

        )


def test_excessive_payload_rejected():

    with pytest.raises(ClimateAdapterError):

        validate_climate_response(

            b"x" * (MAX_RESPONSE_BYTES + 1),

            "era5",

            DATES,

            "Asia/Kolkata",

        )


def test_unsupported_model_rejected():

    with pytest.raises(ClimateAdapterError):

        validate_climate_response(

            b"{}",

            "unknown_model",

            DATES,

            "Asia/Kolkata",

        )


def test_json_serializable_result():

    result = acquire()

    json.dumps(

        result,

        allow_nan=False,

    )
