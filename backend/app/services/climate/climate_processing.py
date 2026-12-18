"""Historical climate aggregation with explicit completeness checks."""

import math

from calendar import monthrange
from datetime import date, timedelta
from statistics import mean


PROCESSING_VERSION = "climate_aggregation_v1"

RAINY_DAY_THRESHOLD_MM = 1.0

DAY = timedelta(days=1)


METRICS = {

    "mean_temperature_c": (

        "era5_land",
        "temperature_2m_mean",
        "mean",
        "degC",

    ),

    "minimum_temperature_c": (

        "era5_land",
        "temperature_2m_min",
        "min",
        "degC",

    ),

    "maximum_temperature_c": (

        "era5_land",
        "temperature_2m_max",
        "max",
        "degC",

    ),

    "total_rainfall_mm": (

        "era5",
        "rain_sum",
        "sum",
        "mm",

    ),

    "total_precipitation_mm": (

        "era5",
        "precipitation_sum",
        "sum",
        "mm",

    ),

    "total_solar_radiation_mj_m2": (

        "era5",
        "shortwave_radiation_sum",
        "sum",
        "MJ/m2",

    ),

    "maximum_wind_speed_kmh": (

        "era5",
        "wind_speed_10m_max",
        "max",
        "km/h",

    ),

    "rainy_days": (

        "era5",
        "rain_sum",
        "rainy_days",
        "days",

    ),

}


def finite_number(value):

    return (

        isinstance(value, (int, float))

        and not isinstance(value, bool)

        and math.isfinite(value)

    )


def parse_dates(values):

    dates = [

        date.fromisoformat(value)

        for value in values

    ]

    if not dates:

        raise ValueError("No climate dates available.")

    if dates != sorted(set(dates)):

        raise ValueError(

            "Climate dates must be unique and chronological."

        )

    return dates


def month_bounds(day):

    return (

        date(day.year, day.month, 1),

        date(

            day.year,

            day.month,

            monthrange(day.year, day.month)[1],

        ),

    )


def season_bounds(day):

    year = day.year

    month = day.month

    if month == 12:

        start = date(year, 12, 1)

        end = date(year + 1, 3, 1) - DAY

        label = f"{year + 1}-DJF"

    elif month <= 2:

        start = date(year - 1, 12, 1)

        end = date(year, 3, 1) - DAY

        label = f"{year}-DJF"

    elif month <= 5:

        start = date(year, 3, 1)

        end = date(year, 5, 31)

        label = f"{year}-MAM"

    elif month <= 8:

        start = date(year, 6, 1)

        end = date(year, 8, 31)

        label = f"{year}-JJA"

    else:

        start = date(year, 9, 1)

        end = date(year, 11, 30)

        label = f"{year}-SON"

    return label, start, end


def calculate_statistic(values, method):

    if method == "mean":

        return mean(values)

    if method == "min":

        return min(values)

    if method == "max":

        return max(values)

    if method == "sum":

        return math.fsum(values)

    if method == "rainy_days":

        return sum(

            value >= RAINY_DAY_THRESHOLD_MM

            for value in values

        )

    raise ValueError("Unsupported statistic.")


def prepare_daily_records(acquisition):

    models = acquisition["models"]

    land = models["era5_land"]["daily"]

    atmosphere = models["era5"]["daily"]

    dates = parse_dates(land["time"])

    if atmosphere["time"] != land["time"]:

        raise ValueError("Climate model dates do not align.")

    if (

        dates[0].isoformat()

        != acquisition["start_date"]

        or dates[-1].isoformat()

        != acquisition["end_date"]

    ):

        raise ValueError("Climate date range does not match acquisition.")

    expected_count = (

        dates[-1] - dates[0]

    ).days + 1

    if len(dates) != expected_count:

        raise ValueError("Climate date sequence contains gaps.")

    checked = set()

    for model, variable, method, unit in METRICS.values():

        key = (model, variable)

        if key in checked:

            continue

        values = models[model]["daily"].get(

            variable

        )

        if not isinstance(values, list):

            raise ValueError(f"Missing variable: {variable}")

        if len(values) != len(dates):

            raise ValueError(f"Record mismatch: {variable}")

        for value in values:

            if value is None:

                continue

            if not finite_number(value):

                raise ValueError(f"Invalid value: {variable}")

            if (

                not variable.startswith("temperature_")

                and value < 0

            ):

                raise ValueError(f"Negative value: {variable}")

        checked.add(key)

    return dates, models


def summarize_period(

    label,

    period_type,

    start,

    end,

    dates,

    models,

):

    indices = [

        index

        for index, day in enumerate(dates)

        if start <= day <= end

    ]

    expected_days = (end - start).days + 1

    acquired_days = len(indices)

    results = {}

    for metric, specification in METRICS.items():

        model, variable, method, unit = specification

        source = models[model]

        values = source["daily"][variable]

        available = [

            values[index]

            for index in indices

            if values[index] is not None

        ]

        valid_days = len(available)

        complete = (

            acquired_days == expected_days

            and valid_days == expected_days

        )

        if complete:

            value = calculate_statistic(

                available,

                method,

            )

            status = "complete"

        elif valid_days == 0:

            value = None

            status = "no_data"

        else:

            value = None

            status = "incomplete"

        results[metric] = {

            "value": value,

            "unit": unit,

            "status": status,

            "model": model,

            "source_variable": variable,

            "aggregation_method": method,

            "expected_days": expected_days,

            "acquired_days": acquired_days,

            "valid_days": valid_days,

            "missing_days": (

                expected_days - valid_days

            ),

            "coverage_fraction": (

                valid_days / expected_days

            ),

        }

    metric_statuses = [

        metric["status"]

        for metric in results.values()

    ]

    if all(

        status == "complete"

        for status in metric_statuses

    ):

        status = "complete"

    elif all(

        status == "no_data"

        for status in metric_statuses

    ):

        status = "no_data"

    else:

        status = "partial"

    return {

        "label": label,

        "period_type": period_type,

        "start_date": start.isoformat(),

        "end_date": end.isoformat(),

        "expected_days": expected_days,

        "acquired_days": acquired_days,

        "calendar_coverage_fraction": (

            acquired_days / expected_days

        ),

        "status": status,

        "metrics": results,

    }


def aggregate_historical_climate(acquisition):

    dates, models = prepare_daily_records(

        acquisition

    )

    monthly = {}

    seasonal = {}

    annual = {}

    for day in dates:

        monthly[

            day.strftime("%Y-%m")

        ] = month_bounds(day)

        label, start, end = season_bounds(day)

        seasonal[label] = (start, end)

        annual[str(day.year)] = (

            date(day.year, 1, 1),

            date(day.year, 12, 31),

        )

    def summarize(groups, period_type):

        return [

            summarize_period(

                label,

                period_type,

                bounds[0],

                bounds[1],

                dates,

                models,

            )

            for label, bounds in sorted(

                groups.items(),

                key=lambda item: item[1][0],

            )

        ]

    provenance = {}

    for model in ("era5_land", "era5"):

        source = models[model]["provenance"]

        provenance[model] = {

            "model": model,

            "nominal_resolution_degrees": (

                source["nominal_resolution_degrees"]

            ),

            "payload_sha256": (

                source["payload_sha256"]

            ),

            "evidence_type": "reanalysis",

        }

    return {

        "processing_version": PROCESSING_VERSION,

        "start_date": dates[0].isoformat(),

        "end_date": dates[-1].isoformat(),

        "timezone": acquisition["timezone"],

        "daily_record_count": len(dates),

        "rainy_day_threshold_mm": (

            RAINY_DAY_THRESHOLD_MM

        ),

        "season_definition": (

            "meteorological_three_month_seasons"

        ),

        "completeness_policy": (

            "full_calendar_period_and_all_variable_days_required"

        ),

        "monthly": summarize(monthly, "monthly"),

        "seasonal": summarize(seasonal, "seasonal"),

        "annual": summarize(annual, "annual"),

        "source_provenance": provenance,

        "quality_flags": [

            "reanalysis_estimates",

            "not_direct_field_measurements",

            "mixed_native_spatial_resolutions",

            "incomplete_period_statistics_withheld",

            "meteorological_seasons_not_crop_calendars",

            "not_a_long_term_climate_normal",

        ],

    }
