import json

from datetime import date, timedelta

import pytest

from app.services.climate.climate_processing import (
    aggregate_historical_climate,
    season_bounds,
)


def make_acquisition(

    start=date(2025, 7, 1),

    end=date(2025, 7, 31),

):

    count = (end - start).days + 1

    dates = [

        (

            start + timedelta(days=index)

        ).isoformat()

        for index in range(count)

    ]

    return {

        "start_date": start.isoformat(),

        "end_date": end.isoformat(),

        "timezone": "Asia/Kolkata",

        "models": {

            "era5_land": {

                "daily": {

                    "time": list(dates),

                    "temperature_2m_min": [20.0] * count,

                    "temperature_2m_mean": [25.0] * count,

                    "temperature_2m_max": [30.0] * count,

                },

                "provenance": {

                    "nominal_resolution_degrees": 0.1,

                    "payload_sha256": "a" * 64,

                },

            },

            "era5": {

                "daily": {

                    "time": list(dates),

                    "rain_sum": [2.0] * count,

                    "precipitation_sum": [2.0] * count,

                    "shortwave_radiation_sum": [15.0] * count,

                    "wind_speed_10m_max": [10.0] * count,

                },

                "provenance": {

                    "nominal_resolution_degrees": 0.25,

                    "payload_sha256": "b" * 64,

                },

            },

        },

    }


def test_monthly_rainfall():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    month = result["monthly"][0]

    assert month["status"] == "complete"

    assert month["metrics"][

        "total_rainfall_mm"

    ]["value"] == 62.0


def test_monthly_temperature_statistics():

    metrics = aggregate_historical_climate(

        make_acquisition()

    )["monthly"][0]["metrics"]

    assert metrics["mean_temperature_c"]["value"] == 25.0

    assert metrics["minimum_temperature_c"]["value"] == 20.0

    assert metrics["maximum_temperature_c"]["value"] == 30.0


def test_monthly_solar_radiation():

    metrics = aggregate_historical_climate(

        make_acquisition()

    )["monthly"][0]["metrics"]

    assert metrics[

        "total_solar_radiation_mj_m2"

    ]["value"] == 465.0


def test_monthly_wind_speed():

    metrics = aggregate_historical_climate(

        make_acquisition()

    )["monthly"][0]["metrics"]

    assert metrics[

        "maximum_wind_speed_kmh"

    ]["value"] == 10.0


def test_rainy_days():

    metrics = aggregate_historical_climate(

        make_acquisition()

    )["monthly"][0]["metrics"]

    assert metrics["rainy_days"]["value"] == 31


def test_exact_rainy_day_threshold():

    acquisition = make_acquisition()

    values = acquisition["models"]["era5"]["daily"]

    values["rain_sum"] = [0.0] * 29 + [0.9, 1.0]

    result = aggregate_historical_climate(

        acquisition

    )

    metrics = result["monthly"][0]["metrics"]

    assert metrics["rainy_days"]["value"] == 1


def test_zero_rainfall_preserved():

    acquisition = make_acquisition()

    acquisition["models"]["era5"]["daily"][

        "rain_sum"

    ] = [0.0] * 31

    metrics = aggregate_historical_climate(

        acquisition

    )["monthly"][0]["metrics"]

    assert metrics["total_rainfall_mm"]["value"] == 0.0

    assert metrics["rainy_days"]["value"] == 0


def test_missing_rainfall_withholds_total():

    acquisition = make_acquisition()

    acquisition["models"]["era5"]["daily"][

        "rain_sum"

    ][0] = None

    month = aggregate_historical_climate(

        acquisition

    )["monthly"][0]

    metric = month["metrics"]["total_rainfall_mm"]

    assert month["status"] == "partial"

    assert metric["value"] is None

    assert metric["valid_days"] == 30

    assert metric["missing_days"] == 1


def test_all_missing_rainfall():

    acquisition = make_acquisition()

    acquisition["models"]["era5"]["daily"][

        "rain_sum"

    ] = [None] * 31

    metric = aggregate_historical_climate(

        acquisition

    )["monthly"][0]["metrics"]["total_rainfall_mm"]

    assert metric["status"] == "no_data"

    assert metric["value"] is None


def test_partial_month_withheld():

    acquisition = make_acquisition(

        date(2025, 7, 10),

        date(2025, 7, 20),

    )

    month = aggregate_historical_climate(

        acquisition

    )["monthly"][0]

    assert month["expected_days"] == 31

    assert month["acquired_days"] == 11

    assert month["metrics"][

        "total_rainfall_mm"

    ]["value"] is None


def test_complete_calendar_year():

    acquisition = make_acquisition(

        date(2025, 1, 1),

        date(2025, 12, 31),

    )

    result = aggregate_historical_climate(

        acquisition

    )

    assert len(result["monthly"]) == 12

    year = result["annual"][0]

    assert year["expected_days"] == 365

    assert year["status"] == "complete"

    assert year["metrics"][

        "total_rainfall_mm"

    ]["value"] == 730.0


def test_leap_year_coverage():

    acquisition = make_acquisition(

        date(2024, 1, 1),

        date(2024, 12, 31),

    )

    result = aggregate_historical_climate(

        acquisition

    )

    assert result["annual"][0]["expected_days"] == 366

    assert result["monthly"][1]["expected_days"] == 29

    assert result["annual"][0]["metrics"][

        "total_rainfall_mm"

    ]["value"] == 732.0


def test_partial_year_withheld():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    assert result["annual"][0]["status"] == "partial"

    assert result["annual"][0]["metrics"][

        "total_rainfall_mm"

    ]["value"] is None


def test_cross_year_season_bounds():

    label, start, end = season_bounds(

        date(2024, 12, 15)

    )

    assert label == "2025-DJF"

    assert start == date(2024, 12, 1)

    assert end == date(2025, 2, 28)


def test_complete_cross_year_season():

    acquisition = make_acquisition(

        date(2024, 12, 1),

        date(2025, 2, 28),

    )

    result = aggregate_historical_climate(

        acquisition

    )

    season = result["seasonal"][0]

    assert season["label"] == "2025-DJF"

    assert season["expected_days"] == 90

    assert season["status"] == "complete"

    assert season["metrics"][

        "total_rainfall_mm"

    ]["value"] == 180.0


def test_partial_season_withheld():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    season = result["seasonal"][0]

    assert season["label"] == "2025-JJA"

    assert season["status"] == "partial"

    assert season["metrics"][

        "total_rainfall_mm"

    ]["value"] is None


def test_model_date_mismatch_rejected():

    acquisition = make_acquisition()

    acquisition["models"]["era5"]["daily"][

        "time"

    ][0] = "2025-06-30"

    with pytest.raises(ValueError):

        aggregate_historical_climate(acquisition)


def test_duplicate_dates_rejected():

    acquisition = make_acquisition()

    for model in acquisition["models"].values():

        dates = model["daily"]["time"]

        dates[1] = dates[0]

    with pytest.raises(ValueError):

        aggregate_historical_climate(acquisition)


def test_nonfinite_values_rejected():

    acquisition = make_acquisition()

    acquisition["models"]["era5"]["daily"][

        "rain_sum"

    ][0] = float("nan")

    with pytest.raises(ValueError):

        aggregate_historical_climate(acquisition)


def test_source_provenance_preserved():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    provenance = result["source_provenance"]

    assert provenance["era5"]["nominal_resolution_degrees"] == 0.25

    assert provenance["era5_land"]["nominal_resolution_degrees"] == 0.1

    assert provenance["era5"]["payload_sha256"] == "b" * 64


def test_metric_source_preserved():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    metrics = result["monthly"][0]["metrics"]

    assert metrics["total_rainfall_mm"]["model"] == "era5"

    assert metrics["mean_temperature_c"]["model"] == "era5_land"


def test_json_serializable_result():

    result = aggregate_historical_climate(

        make_acquisition()

    )

    json.dumps(result, allow_nan=False)
