"""Native-resolution GAEZ v5 agricultural suitability processing."""

from math import fsum, isfinite
from numbers import Real


PROCESSING_VERSION = "gaez_processing_v1"

CLASS_LABELS = {
    0: "no_data",
    1: "very_high",
    2: "high",
    3: "good",
    4: "medium",
    5: "moderate",
    6: "marginal",
    7: "very_marginal",
    8: "not_suitable",
    9: "water",
}


class GAEZProcessingError(ValueError):
    """Invalid agricultural raster evidence."""


def finite_number(value, name):

    if isinstance(value, bool) or not isinstance(value, Real):
        raise GAEZProcessingError(f"Invalid {name}.")

    result = float(value)

    if not isfinite(result):
        raise GAEZProcessingError(f"Nonfinite {name}.")

    return result


def decode_class(value):

    if value is None:
        return 0

    number = finite_number(value, "class code")

    if not number.is_integer() or int(number) not in CLASS_LABELS:
        raise GAEZProcessingError("Unknown suitability class.")

    return int(number)


def decode_index(value):

    if value is None:
        return None

    number = finite_number(value, "continuous index")

    if number == -9:
        return None

    if not number.is_integer() or not 0 <= number <= 10000:
        raise GAEZProcessingError("Index outside native encoding.")

    return int(number)


def class_from_index(value):

    index = decode_index(value)

    if index is None:
        return 0

    for threshold, code in (
        (8500, 1),
        (7000, 2),
        (5500, 3),
        (4000, 4),
        (2500, 5),
        (1000, 6),
        (0, 7),
    ):
        if index > threshold:
            return code

    return 8


def analyze_gaez_cells(
    cells,
    field_area_m2,
    minimum_valid_fraction=0.8,
):

    field_area = finite_number(
        field_area_m2,
        "field area",
    )

    minimum_fraction = finite_number(
        minimum_valid_fraction,
        "coverage threshold",
    )

    if field_area <= 0:
        raise GAEZProcessingError("Field area must be positive.")

    if not 0 < minimum_fraction <= 1:
        raise GAEZProcessingError("Invalid coverage threshold.")

    seen = set()
    observed_areas = []
    valid_areas = []
    weighted_values = []
    valid_values = []
    water_areas = []
    missing_areas = []
    conflict_areas = []
    class_areas = {}

    for cell in cells:

        row = finite_number(cell["native_row"], "row")
        col = finite_number(cell["native_column"], "column")

        if (
            not row.is_integer()
            or not col.is_integer()
            or row < 0
            or col < 0
        ):
            raise GAEZProcessingError("Invalid cell identifier.")

        key = (int(row), int(col))

        if key in seen:
            raise GAEZProcessingError("Duplicate native cell.")

        seen.add(key)

        area = finite_number(
            cell["intersection_m2"],
            "intersection area",
        )

        if area <= 0:
            raise GAEZProcessingError("Nonpositive intersection.")

        code = decode_class(cell["class_raw"])

        index = decode_index(
            cell["continuous_index_raw"]
        )

        observed_areas.append(area)

        class_areas.setdefault(code, []).append(area)

        if code == 9:
            water_areas.append(area)
            continue

        if code == 0 or index is None:
            missing_areas.append(area)
            continue

        if class_from_index(index) != code:
            conflict_areas.append(area)
            continue

        valid_areas.append(area)
        weighted_values.append(index * area)
        valid_values.append(index)

    observed_area = fsum(observed_areas)
    valid_area = fsum(valid_areas)
    water_area = fsum(water_areas)
    missing_area = fsum(missing_areas)
    conflict_area = fsum(conflict_areas)

    tolerance = max(0.000001, field_area * 0.000001)

    if observed_area > field_area + tolerance:
        raise GAEZProcessingError("Field area exceeded.")

    coverage = min(1.0, observed_area / field_area)
    valid_fraction = min(1.0, valid_area / field_area)

    uncovered_area = max(0.0, field_area - observed_area)

    if conflict_area > 0:
        status = "inconsistent_encoding"

    elif valid_area == 0:
        status = "no_data"

    elif valid_fraction < minimum_fraction:
        status = "insufficient_coverage"

    else:
        status = "succeeded"

    publishable = status == "succeeded"

    summary = None

    if publishable:

        weighted_index = fsum(weighted_values) / valid_area

        summary = {
            "weighted_index_native": weighted_index,
            "weighted_index_0_100": weighted_index / 100,
            "minimum_index_native": min(valid_values),
            "maximum_index_native": max(valid_values),
            "minimum_index_0_100": min(valid_values) / 100,
            "maximum_index_0_100": max(valid_values) / 100,
        }

    distribution = []

    for code, areas in sorted(class_areas.items()):

        area = fsum(areas)

        distribution.append({
            "class_code": code,
            "class_label": CLASS_LABELS[code],
            "intersection_area_m2": area,
            "field_coverage_percent": area / field_area * 100,
        })

    return {
        "processing_version": PROCESSING_VERSION,
        "status": status,
        "publishable": publishable,
        "field_area_m2": field_area,
        "native_cell_count": len(seen),
        "valid_cell_count": len(valid_values),
        "geometrical_coverage_fraction": coverage,
        "valid_area_m2": valid_area,
        "valid_area_fraction": valid_fraction,
        "minimum_valid_fraction": minimum_fraction,
        "water_area_m2": water_area,
        "missing_area_m2": missing_area,
        "conflicting_area_m2": conflict_area,
        "uncovered_area_m2": uncovered_area,
        "class_distribution": distribution,
        "summary": summary,
        "quality_flags": [
            "regional_agro_ecological_model",
            "native_resolution_preserved",
            "intersection_area_weighted",
            "historical_model_estimate",
            "not_direct_field_measurement",
            "not_crop_success_probability",
            "not_independent_crop_recommendation",
        ],
    }
