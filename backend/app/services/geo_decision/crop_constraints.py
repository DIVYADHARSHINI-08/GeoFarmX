"""Scientific reference screening for crop constraints."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import fsum, isfinite

from app.services.geo_decision.crop_requirements import (
    REQUIREMENTS_VERSION,
    get_crop_requirements,
)


CONSTRAINT_VERSION = "crop_constraints_v1"


class CropConstraintError(ValueError):
    """Invalid scientific constraint input."""


@dataclass(frozen=True, slots=True)
class DailyRainfall:

    day: date
    value_mm: float


def validate_rainfall_value(value):

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or value < 0
    ):

        raise CropConstraintError(
            "Rainfall must be finite and non-negative."
        )


def aggregate_annual_rainfall(
    observations,
    year,
):

    if (
        isinstance(year, bool)
        or not isinstance(year, int)
        or not 1 <= year <= 9998
    ):

        raise CropConstraintError(
            "Invalid calendar year."
        )

    start = date(year, 1, 1)
    end = date(year + 1, 1, 1)

    expected_count = (end - start).days

    expected_days = {
        start + timedelta(days=offset)
        for offset in range(expected_count)
    }

    values = {}

    for observation in observations:

        if (
            type(observation.day) is not date
            or observation.day not in expected_days
        ):

            raise CropConstraintError(
                "Observation outside calendar year."
            )

        if observation.day in values:

            raise CropConstraintError(
                "Duplicate daily rainfall observation."
            )

        validate_rainfall_value(
            observation.value_mm
        )

        values[observation.day] = (
            observation.value_mm
        )

    missing_days = expected_days - set(values)

    result = {
        "year": year,
        "period_start": start.isoformat(),
        "period_end_exclusive": end.isoformat(),
        "expected_days": expected_count,
        "valid_days": len(values),
        "missing_days": len(missing_days),
        "coverage_fraction": (
            len(values) / expected_count
        ),
        "annual_rainfall_mm": None,
        "status": "insufficient_data",
    }

    if missing_days:

        return result

    try:

        total = fsum(
            values[day]
            for day in sorted(values)
        )

    except OverflowError as exc:

        raise CropConstraintError(
            "Annual rainfall aggregation overflow."
        ) from exc

    validate_rainfall_value(total)

    result["annual_rainfall_mm"] = total

    result["status"] = "available"

    return result


def screen_annual_rainfall(
    crop_code,
    observations,
    year,
):

    crop = get_crop_requirements(crop_code)

    requirement = next(
        item
        for item in crop.requirements
        if item.variable == "annual_precipitation"
    )

    annual = aggregate_annual_rainfall(
        observations,
        year,
    )

    value = annual["annual_rainfall_mm"]

    if value is None:

        status = "insufficient_data"

    elif (
        requirement.optimal_min
        <= value
        <= requirement.optimal_max
    ):

        status = "within_optimal_range"

    elif (
        requirement.absolute_min
        <= value
        <= requirement.absolute_max
    ):

        status = "within_absolute_range"

    else:

        status = "outside_published_range"

    return {
        "constraint_version": CONSTRAINT_VERSION,

        "requirements_version": REQUIREMENTS_VERSION,

        "crop_code": crop.crop_code,

        "gaez_crop_code": crop.gaez_crop_code,

        "common_name": crop.common_name,

        "variable": "annual_rainfall",

        "unit": "mm/year",

        "status": status,

        "annual_evidence": annual,

        "reference": {
            "absolute_min": requirement.absolute_min,
            "optimal_min": requirement.optimal_min,
            "optimal_max": requirement.optimal_max,
            "absolute_max": requirement.absolute_max,
            "source_url": crop.source_url,
        },

        "analysis_scope": (
            "Historical annual rainfall reference screening."
        ),

        "limitations": [
            "One calendar year is not a climate normal.",
            "Rainfall is not crop water availability.",
            "Seasonal distribution is not assessed.",
            "Irrigation and evapotranspiration are not assessed.",
            "A reference-range comparison is not a "
            "complete crop suitability determination.",
            "No crop recommendation is generated.",
        ],

        "suitability_score": None,

        "decision_readiness_assessed": False,

        "prediction_performed": False,

        "recommendation_generated": False,
    }
