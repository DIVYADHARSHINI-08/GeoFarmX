"""Deterministic calendar-year climate descriptions from saved daily evidence."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite
from uuid import UUID

from app.services.climate.climate_processing import (
    METRICS,
    PROCESSING_VERSION,
    RAINY_DAY_THRESHOLD_MM,
    summarize_period,
    season_bounds,
)
from app.services.climate.historical_climate_adapter import (
    MAX_REQUEST_DAYS,
    MINIMUM_DATE,
    MODEL_CONFIGURATIONS,
)


ANALYSIS_VERSION = "climate_reference_analysis_v1"
SEASONAL_ANALYSIS_VERSION = "climate_reference_analysis_v2"
DAY = timedelta(days=1)


class ClimateAnalysisError(ValueError):
    """Inconsistent or unsupported climate analytical input."""


def require(condition, message):
    if not condition:
        raise ClimateAnalysisError(message)


def validate_year(year):
    require(
        type(year) is int and MINIMUM_DATE.year <= year <= 9998,
        "Unsupported climate calendar year.",
    )


def finite_number(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class DailyClimateEvidence:
    day: date
    model: str
    variable: str
    value: float
    observation_id: UUID


def summarize_calendar_year(year, batch_dates, observations, *, include_seasons=False):
    """Describe each full calendar month and year, withholding incomplete metrics.

    batch_dates are the selected acquisition's declared calendar dates, not
    observed valid days. Observations contain only eligible saved values.
    No interpolation, gap filling or multi-acquisition merging is performed.
    """
    validate_year(year)
    require(type(include_seasons) is bool, "Invalid seasonal analysis option.")

    dates = list(batch_dates)

    require(
        all(type(day) is date and day >= MINIMUM_DATE for day in dates),
        "Invalid climate batch calendar date.",
    )
    require(
        len(dates) <= MAX_REQUEST_DAYS
        and len(set(dates)) == len(dates),
        "Invalid or duplicate climate batch dates.",
    )
    dates.sort()
    require(
        all(right - left == DAY for left, right in zip(dates, dates[1:])),
        "Climate batch calendar dates are not contiguous.",
    )
    indices = {day: index for index, day in enumerate(dates)}
    models = {
        model: {
            "daily": {
                "time": [day.isoformat() for day in dates],
                **{variable: [None] * len(dates)
                   for variable in configuration["variables"]},
            },
        }
        for model, configuration in MODEL_CONFIGURATIONS.items()
    }

    evidence = {}
    identifiers = set()
    for item in observations:
        require(
            isinstance(item, DailyClimateEvidence)
            and type(item.day) is date
            and isinstance(item.observation_id, UUID),
            "Invalid daily climate evidence identity.",
        )
        require(item.day in indices, "Climate observation outside batch calendar.")
        require(
            isinstance(item.model, str) and item.model in models
            and isinstance(item.variable, str)
            and item.variable in MODEL_CONFIGURATIONS[item.model]["variables"],
            "Unsupported climate model-variable combination.",
        )
        require(
            finite_number(item.value)
            and (item.variable.startswith("temperature_") or item.value >= 0),
            "Invalid daily climate numeric value.",
        )
        key = (item.model, item.variable, item.day)
        require(
            key not in evidence and item.observation_id not in identifiers,
            "Duplicate climate date-variable or observation identity.",
        )
        evidence[key] = item.observation_id
        identifiers.add(item.observation_id)
        models[item.model]["daily"][item.variable][indices[item.day]] = item.value

    land = models["era5_land"]["daily"]
    for low, mean, high in zip(
        land["temperature_2m_min"], land["temperature_2m_mean"],
        land["temperature_2m_max"],
    ):
        require(
            (low is None or mean is None or low <= mean)
            and (mean is None or high is None or mean <= high)
            and (low is None or high is None or low <= high),
            "Inconsistent daily minimum/mean/maximum temperature.",
        )
    atmosphere = models["era5"]["daily"]
    for rain, precipitation in zip(atmosphere["rain_sum"], atmosphere["precipitation_sum"]):
        require(
            rain is None or precipitation is None or rain <= precipitation + 0.11,
            "Rainfall exceeds total precipitation.",
        )

    def period(label, period_type, start, end):
        try:
            result = summarize_period(label, period_type, start, end, dates, models)
        except (OverflowError, ArithmeticError, ValueError) as exc:
            raise ClimateAnalysisError("Climate aggregation failed.") from exc

        # Explicitly rename calendar coverage: dates describe the selected
        # retrieval interval, not proof that daily observations were usable.
        result["batch_calendar_days"] = result.pop("acquired_days")
        result["batch_calendar_coverage_fraction"] = result.pop(
            "calendar_coverage_fraction"
        )

        for metric, spec in METRICS.items():
            model, variable, _, _ = spec
            entry = result["metrics"][metric]
            entry["batch_calendar_days"] = entry.pop("acquired_days")
            ids = [
                str(evidence[(model, variable, day)])
                for day in dates
                if start <= day <= end and (model, variable, day) in evidence
            ]
            require(
                len(ids) == entry["valid_days"],
                "Climate metric evidence count mismatch.",
            )
            require(
                entry["value"] is None or finite_number(entry["value"]),
                "Climate aggregate is not finite.",
            )
            entry["observation_ids"] = ids
        return result

    annual = period(str(year), "annual", date(year, 1, 1), date(year, 12, 31))
    monthly = [
        period(
            f"{year:04d}-{month:02d}", "monthly",
            date(year, month, 1), date(year, month, monthrange(year, month)[1]),
        )
        for month in range(1, 13)
    ]

    annual_ids = sorted({
        identifier
        for entry in annual["metrics"].values()
        for identifier in entry["observation_ids"]
    })

    report = {
        "analysis_version": ANALYSIS_VERSION,
        "aggregation_version": PROCESSING_VERSION,
        "assessment_year": year,
        "analysis_status": (
            "complete" if annual["status"] == "complete"
            else "partial" if annual_ids else "insufficient_data"
        ),
        "annual": annual,
        "monthly": monthly,
        "rainy_day_threshold_mm": RAINY_DAY_THRESHOLD_MM,
        "observation_ids": annual_ids,
        "observation_count": len(annual_ids),
        "prediction_performed": False,
        "recommendation_generated": False,
        "external_acquisition_performed": False,
        "climate_normal_assessed": False,
        "trend_assessed": False,
        "limitations": [
            "Historical ERA5 and ERA5-Land grid-cell reanalysis estimates, "
            "not direct field measurements.",
            "Calendar-period statistics are released only for complete daily "
            "variable coverage. Missing days are not treated as zero.",
            "Temperature and atmospheric variables retain their separate model "
            "sources and native spatial resolutions.",
            "Mean temperature is the arithmetic mean of daily mean temperatures; "
            "minimum and maximum are extrema of daily minima and maxima.",
            "One calendar year does not establish a long-term climate normal "
            "or climate trend.",
            "Rainfall does not establish crop water availability or irrigation need.",
        ],
    }

    if not include_seasons:
        return report

    # Include every meteorological season intersecting the requested year,
    # including both DJF boundary seasons. The DJF label is the ending year.
    # Use adjacent-year days only if present in this same selected batch.
    season_dates = [date(year, month, 1) for month in (1, 3, 6, 9, 12)]
    seasonal = [
        period(label, "seasonal", start, end)
        for label, start, end in map(season_bounds, season_dates)
    ]
    seasonal_ids = sorted({
        identifier
        for entry in seasonal
        for metric in entry["metrics"].values()
        for identifier in metric["observation_ids"]
    })
    all_ids = sorted(set(annual_ids) | set(seasonal_ids))
    counts = {status: sum(p["status"] == status for p in seasonal)
              for status in ("complete", "partial", "no_data")}
    report.update({
        "analysis_version": SEASONAL_ANALYSIS_VERSION,
        "season_definition": "meteorological_three_month_seasons",
        "season_year_convention": "DJF_label_is_ending_year",
        "season_selection": "all_seasons_intersecting_assessment_year",
        "analysis_status_scope": "calendar_year",
        "seasonal": seasonal,
        "seasonal_summary": {
            "complete_periods": counts["complete"],
            "partial_periods": counts["partial"],
            "no_data_periods": counts["no_data"],
        },
        "annual_observation_ids": annual_ids,
        "annual_observation_count": len(annual_ids),
        "seasonal_observation_count": len(seasonal_ids),
        "observation_ids": all_ids,
        "observation_count": len(all_ids),
    })
    report["limitations"].extend([
        "Meteorological three-month seasons are not regional crop calendars "
        "or monsoon definitions.",
        "Both DJF seasons intersecting the assessment year are shown; "
        "incomplete cross-year windows are withheld without another acquisition.",
        "Seasonal observations outside the calendar year are included only "
        "when present in the same saved climate batch.",
        "The overall analysis status describes annual coverage; seasonal "
        "coverage is reported separately.",
    ])
    return report


def summarize_climate_with_seasons(year, batch_dates, observations):
    """Version 2 report with annual, monthly and meteorological seasonal periods."""
    return summarize_calendar_year(year, batch_dates, observations, include_seasons=True)
