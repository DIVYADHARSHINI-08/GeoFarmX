"""Provenance-aware field-to-watershed spatial analysis."""

import math

from dataclasses import dataclass

from pyproj import Transformer

from shapely import transform, unary_union

from shapely.geometry import (
    Polygon,
    MultiPolygon,
    shape,
)


PROCESSING_VERSION = "hydrology_spatial_v1"

AREA_CRS = "EPSG:6933"

SUPPORTED_LEVELS = (6, 8)

PROJECTOR = Transformer.from_crs(
    "EPSG:4326",
    AREA_CRS,
    always_xy=True,
)


@dataclass(frozen=True)
class BasinFeature:

    level: int

    basin_id: str

    pfaf_id: str

    geometry: Polygon | MultiPolygon

    next_downstream_id: str | None = None

    main_basin_id: str | None = None

    sub_basin_area_km2: float | None = None

    upstream_area_km2: float | None = None

    endorheic_indicator: int | None = None

    coastal_indicator: int | None = None


def validate_polygon(geometry):

    if isinstance(geometry, dict):

        geometry = shape(geometry)

    if not isinstance(
        geometry,
        (Polygon, MultiPolygon),
    ):

        raise ValueError(
            "Polygon or MultiPolygon required."
        )

    if geometry.is_empty:

        raise ValueError(
            "Empty geometry is not supported."
        )

    if not geometry.is_valid:

        raise ValueError(
            "Invalid polygon geometry."
        )

    west, south, east, north = geometry.bounds

    if not all(
        math.isfinite(value)
        for value in geometry.bounds
    ):

        raise ValueError(
            "Non-finite geometry coordinates."
        )

    if west < -180 or east > 180:

        raise ValueError(
            "Invalid longitude bounds."
        )

    if south < -86 or north > 86:

        raise ValueError(
            "Geometry outside supported area CRS bounds."
        )

    if east - west >= 180:

        raise ValueError(
            "Antimeridian-crossing or excessively "
            "wide geometry is not supported."
        )

    return geometry


def project_geometry(geometry):

    return transform(
        geometry,
        PROJECTOR.transform,
        interleaved=False,
    )


def area_m2(geometry):

    result = float(
        project_geometry(geometry).area
    )

    if not math.isfinite(result):

        raise ValueError(
            "Non-finite projected area."
        )

    return result


def validate_basin(feature):

    if feature.level not in SUPPORTED_LEVELS:

        raise ValueError(
            "Unsupported hydrological basin level."
        )

    if (
        not isinstance(feature.basin_id, str)
        or not feature.basin_id.isascii()
        or not feature.basin_id.isdigit()
        or len(feature.basin_id) != 10
    ):

        raise ValueError(
            "Invalid HydroBASINS identifier."
        )

    if (
        not isinstance(feature.pfaf_id, str)
        or not feature.pfaf_id.isascii()
        or not feature.pfaf_id.isdigit()
        or len(feature.pfaf_id) != feature.level
    ):

        raise ValueError(
            "Invalid Pfafstetter code."
        )

    for value in (
        feature.sub_basin_area_km2,
        feature.upstream_area_km2,
    ):

        if value is not None:

            if (
                isinstance(value, bool)
                or not math.isfinite(value)
                or value < 0
            ):

                raise ValueError(
                    "Invalid basin area attribute."
                )

    if feature.endorheic_indicator not in (
        None, 0, 1, 2
    ):

        raise ValueError(
            "Invalid endorheic indicator."
        )

    if feature.coastal_indicator not in (
        None, 0, 1
    ):

        raise ValueError(
            "Invalid coastal indicator."
        )

    validate_polygon(
        feature.geometry
    )


def analyze_field(
    field_geometry,
    basins,
):

    field = validate_polygon(
        field_geometry
    )

    field_area = area_m2(field)

    if field_area <= 0:

        raise ValueError(
            "Field area must be positive."
        )

    tolerance = max(
        0.01,
        field_area * 0.000001,
    )

    grouped = {
        level: []
        for level in SUPPORTED_LEVELS
    }

    seen = set()

    for feature in basins:

        validate_basin(feature)

        key = (
            feature.level,
            feature.basin_id,
        )

        if key in seen:

            raise ValueError(
                "Duplicate basin feature."
            )

        seen.add(key)

        basin_geometry = validate_polygon(
            feature.geometry
        )

        if not basin_geometry.intersects(field):

            continue

        intersection = field.intersection(
            basin_geometry
        )

        if intersection.is_empty:

            continue

        projected = project_geometry(
            intersection
        )

        intersection_area = float(
            projected.area
        )

        if not math.isfinite(
            intersection_area
        ):

            raise ValueError(
                "Non-finite intersection area."
            )

        if intersection_area <= 0:

            continue

        row = {
            "level": feature.level,
            "basin_id": feature.basin_id,
            "pfaf_id": feature.pfaf_id,
            "next_downstream_id": (
                feature.next_downstream_id
            ),
            "main_basin_id": (
                feature.main_basin_id
            ),
            "sub_basin_area_km2": (
                feature.sub_basin_area_km2
            ),
            "upstream_area_km2": (
                feature.upstream_area_km2
            ),
            "endorheic_indicator": (
                feature.endorheic_indicator
            ),
            "coastal_indicator": (
                feature.coastal_indicator
            ),
            "intersection_area_m2": (
                intersection_area
            ),
            "field_coverage_percent": min(
                100.0,
                intersection_area
                / field_area
                * 100,
            ),
        }

        grouped[feature.level].append(
            (row, projected)
        )

    level_results = []

    quality_flags = {
        "historical_hydrological_boundaries",
        "not_direct_water_availability_measurement",
        "not_groundwater_assessment",
        "not_flood_risk_prediction",
    }

    for level in SUPPORTED_LEVELS:

        entries = grouped[level]

        entries.sort(
            key=lambda item: (
                -item[0]["intersection_area_m2"],
                item[0]["basin_id"],
            )
        )

        rows = [
            row
            for row, geometry in entries
        ]

        combined = (
            float(
                unary_union([
                    geometry
                    for row, geometry in entries
                ]).area
            )
            if entries
            else 0.0
        )

        summed = sum(
            row["intersection_area_m2"]
            for row in rows
        )

        overlap = max(
            0.0,
            summed - combined,
        )

        uncovered = max(
            0.0,
            field_area - combined,
        )

        if not rows:

            status = "no_data"

            quality_flags.add(
                f"level_{level}_coverage_unavailable"
            )

        elif (
            combined > field_area + tolerance
            or overlap > tolerance
        ):

            status = "inconsistent"

            quality_flags.add(
                f"level_{level}_geometry_inconsistency"
            )

        elif uncovered > tolerance:

            status = "partial"

            quality_flags.add(
                f"level_{level}_partial_coverage"
            )

        else:

            status = "complete"

        if len(rows) > 1:

            quality_flags.add(
                f"level_{level}_multiple_basins"
            )

        level_results.append({
            "level": level,
            "status": status,
            "basin_count": len(rows),
            "combined_coverage_percent": min(
                100.0,
                combined / field_area * 100,
            ),
            "combined_intersection_area_m2": combined,
            "overlapping_basin_area_m2": overlap,
            "uncovered_field_area_m2": uncovered,
            "dominant_basin_id": (
                rows[0]["basin_id"]
                if rows and status != "inconsistent"
                else None
            ),
            "basins": rows,
        })

    parent_lookup = {}

    for parent_row, parent_geometry in grouped[6]:

        parent_lookup.setdefault(
            parent_row["pfaf_id"],
            [],
        ).append(
            (parent_row, parent_geometry)
        )

    hierarchy = []

    for child_row, child_geometry in grouped[8]:

        expected_code = child_row["pfaf_id"][:6]

        candidates = parent_lookup.get(
            expected_code,
            [],
        )

        parent_id = None

        if len(candidates) == 0:

            relationship_status = "unverified"

        elif len(candidates) > 1:

            relationship_status = "ambiguous"

        else:

            parent_row, parent_geometry = (
                candidates[0]
            )

            child_outside_parent = float(
                child_geometry.difference(
                    parent_geometry
                ).area
            )

            if child_outside_parent <= tolerance:

                relationship_status = "verified"

                parent_id = parent_row["basin_id"]

            else:

                relationship_status = "inconsistent"

        if relationship_status != "verified":

            quality_flags.add(
                "basin_hierarchy_not_fully_verified"
            )

        hierarchy.append({
            "child_level": 8,
            "child_basin_id": child_row["basin_id"],
            "child_pfaf_id": child_row["pfaf_id"],
            "parent_level": 6,
            "parent_basin_id": parent_id,
            "expected_parent_pfaf_id": expected_code,
            "status": relationship_status,
        })

    statuses = {
        result["status"]
        for result in level_results
    }

    if statuses == {"no_data"}:

        overall_status = "no_data"

    elif "inconsistent" in statuses or any(
        row["status"] in (
            "ambiguous",
            "inconsistent",
        )
        for row in hierarchy
    ):

        overall_status = "inconsistent"

    elif (
        statuses == {"complete"}
        and hierarchy
        and all(
            row["status"] == "verified"
            for row in hierarchy
        )
    ):

        overall_status = "complete"

    else:

        overall_status = "partial"

    return {
        "processing_version": PROCESSING_VERSION,
        "source_crs": "EPSG:4326",
        "area_crs": AREA_CRS,
        "field_area_m2": field_area,
        "field_area_hectares": (
            field_area / 10000
        ),
        "area_tolerance_m2": tolerance,
        "status": overall_status,
        "levels": level_results,
        "hierarchy": hierarchy,
        "quality_flags": sorted(quality_flags),
    }
