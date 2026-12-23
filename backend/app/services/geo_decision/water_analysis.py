"""Descriptive historical rainfall distribution from eligible saved evidence.

A rainy day is defined by the existing climate aggregation threshold. A
below-threshold spell is a rainfall description, not a drought diagnosis.
No water balance, crop demand, runoff or irrigation volume is inferred.
"""

from datetime import date, timedelta
from math import fsum, isclose

from app.services.climate.climate_processing import RAINY_DAY_THRESHOLD_MM
from app.services.geo_decision.climate_analysis import (
    summarize_climate_with_seasons,
)

ANALYSIS_VERSION = "water_rainfall_analysis_v1"
DAY = timedelta(days=1)


class WaterAnalysisError(ValueError):
    """Invalid or inconsistent water analytical evidence."""


def require(condition, message):
    if not condition:
        raise WaterAnalysisError(message)


def longest_spell(rows, predicate):
    """Return longest contiguous run, using earliest start on ties."""
    best_start = best_end = start = previous = None
    best_length = length = 0
    for day, value in rows:
        if predicate(value):
            if previous is None or day - previous != DAY or length == 0:
                start = day
                length = 0
            length += 1
            if length > best_length:
                best_length = length
                best_start = start
                best_end = day
        else:
            start = None
            length = 0
        previous = day
    return {
        "days": best_length,
        "start_date": best_start.isoformat() if best_start else None,
        "end_date": best_end.isoformat() if best_end else None,
    }


def summarize_rainfall_period(period, daily):
    metric = period["metrics"]["total_rainfall_mm"]
    rainy_metric = period["metrics"]["rainy_days"]
    start = date.fromisoformat(period["start_date"])
    end = date.fromisoformat(period["end_date"])
    rows = sorted(
        (day, value, identifier)
        for day, (value, identifier) in daily.items()
        if start <= day <= end
    )
    ids = [identifier for _, _, identifier in rows]
    expected = period["expected_days"]
    valid = len(rows)
    require(
        ids == metric["observation_ids"] == rainy_metric["observation_ids"]
        and metric["valid_days"] == rainy_metric["valid_days"] == valid
        and metric["status"] == rainy_metric["status"],
        "Rainfall period evidence mismatch.",
    )
    result = {
        "label": period["label"],
        "period_type": period["period_type"],
        "start_date": period["start_date"],
        "end_date": period["end_date"],
        "expected_days": expected,
        "batch_calendar_days": period["batch_calendar_days"],
        "valid_days": valid,
        "missing_days": expected - valid,
        "coverage_fraction": valid / expected,
        "status": metric["status"],
        "total_rainfall_mm": None,
        "rainy_days": None,
        "below_threshold_days": None,
        "maximum_daily_rainfall_mm": None,
        "maximum_daily_rainfall_date": None,
        "mean_rainfall_per_rainy_day_mm": None,
        "longest_below_threshold_spell": None,
        "longest_rainy_spell": None,
        "observation_ids": ids,
    }
    if metric["status"] != "complete":
        require(metric["value"] is None and rainy_metric["value"] is None,
                "Incomplete rainfall period released a statistic.")
        return result

    require(valid == expected, "Incomplete rainfall evidence.")
    amount = fsum(value for _, value, _ in rows)
    rainy = sum(value >= RAINY_DAY_THRESHOLD_MM for _, value, _ in rows)
    require(isclose(amount, metric["value"], rel_tol=1e-12, abs_tol=1e-9)
            and rainy == rainy_metric["value"],
            "Rainfall statistic disagrees with climate analysis.")
    peak_day, peak_amount, _ = max(rows, key=lambda row: row[1])
    pairs = [(day, value) for day, value, _ in rows]
    result.update({
        "total_rainfall_mm": amount,
        "rainy_days": rainy,
        "below_threshold_days": expected - rainy,
        "maximum_daily_rainfall_mm": peak_amount,
        "maximum_daily_rainfall_date": peak_day.isoformat(),
        "mean_rainfall_per_rainy_day_mm": (
            fsum(v for _, v, _ in rows if v >= RAINY_DAY_THRESHOLD_MM) / rainy
            if rainy else None
        ),
        "longest_below_threshold_spell": longest_spell(
            pairs, lambda value: value < RAINY_DAY_THRESHOLD_MM
        ),
        "longest_rainy_spell": longest_spell(
            pairs, lambda value: value >= RAINY_DAY_THRESHOLD_MM
        ),
    })
    return result


def analyze_rainfall_distribution(year, batch_dates, observations):
    """Validate the existing governed climate input and analyze rainfall only.

    The climate validator enforces calendar alignment, variable compatibility,
    numeric validity, and unique observation identities. Completeness is
    evaluated for rainfall independently of other climate variables.
    """
    rows = list(observations)
    climate = summarize_climate_with_seasons(year, batch_dates, rows)
    daily = {
        item.day: (item.value, str(item.observation_id))
        for item in rows
        if item.model == "era5" and item.variable == "rain_sum"
    }
    annual = summarize_rainfall_period(climate["annual"], daily)
    monthly = [summarize_rainfall_period(p, daily) for p in climate["monthly"]]
    seasonal = [summarize_rainfall_period(p, daily) for p in climate["seasonal"]]
    periods = [annual, *monthly, *seasonal]
    annual_ids = set(annual["observation_ids"])
    require(annual_ids == {
        identifier for p in monthly for identifier in p["observation_ids"]
    }, "Annual and monthly rainfall evidence mismatch.")
    all_ids = sorted({
        identifier for period in periods for identifier in period["observation_ids"]
    })
    concentration = {
        "status": "insufficient_data",
        "wettest_month": None,
        "wettest_month_rainfall_mm": None,
        "wettest_month_share_percent": None,
        "monthly_shares": [],
    }
    if annual["status"] == "complete":
        require(all(p["status"] == "complete" for p in monthly),
                "Complete annual rainfall has an incomplete month.")
        total = annual["total_rainfall_mm"]
        require(isclose(fsum(p["total_rainfall_mm"] for p in monthly), total,
                        rel_tol=1e-12, abs_tol=1e-9),
                "Monthly totals disagree with annual rainfall.")
        if total > 0:
            peak = max(monthly, key=lambda p: p["total_rainfall_mm"])
            concentration = {
                "status": "available",
                "wettest_month": peak["label"],
                "wettest_month_rainfall_mm": peak["total_rainfall_mm"],
                "wettest_month_share_percent": peak["total_rainfall_mm"] / total * 100,
                "monthly_shares": [
                    {"month": p["label"],
                     "share_percent": p["total_rainfall_mm"] / total * 100}
                    for p in monthly
                ],
            }
        else:
            concentration["status"] = "undefined_zero_rainfall"

    return {
        "analysis_version": ANALYSIS_VERSION,
        "climate_analysis_version": climate["analysis_version"],
        "assessment_year": year,
        "analysis_status": (
            "complete" if annual["status"] == "complete"
            else "partial" if annual_ids else "insufficient_data"
        ),
        "analysis_status_scope": "annual_rainfall_only",
        "source_model": "era5",
        "source_variable": "rain_sum",
        "rainy_day_threshold_mm": RAINY_DAY_THRESHOLD_MM,
        "annual": annual,
        "monthly": monthly,
        "seasonal": seasonal,
        "rainfall_concentration": concentration,
        "annual_observation_count": len(annual_ids),
        "seasonal_observation_count": len({
            identifier for p in seasonal for identifier in p["observation_ids"]
        }),
        "observation_ids": all_ids,
        "observation_count": len(all_ids),
        "water_availability_assessed": False,
        "irrigation_requirement_assessed": False,
        "water_balance_assessed": False,
        "groundwater_assessed": False,
        "drought_assessed": False,
        "flood_risk_assessed": False,
        "prediction_performed": False,
        "recommendation_generated": False,
        "external_acquisition_performed": False,
        "limitations": [
            "ERA5 rainfall is historical grid-cell reanalysis, not a field rain gauge.",
            "A rainy day uses the existing 1 mm threshold; below-threshold spells are not drought assessments.",
            "Incomplete periods withhold all rainfall statistics; missing days are not zero.",
            "Spells are clipped to the stated period and never cross its boundaries.",
            "Mean rainfall per rainy day excludes below-threshold amounts.",
            "The wettest month and monthly shares describe only the selected calendar year.",
            "Meteorological seasons are not local crop calendars or monsoon definitions.",
            "Rainfall alone does not quantify crop-available water, runoff, recharge, evapotranspiration or irrigation requirements.",
        ],
    }
