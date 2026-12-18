"""Audited and reproducible HydroBASINS geometry repairs."""

import hashlib
import json

from dataclasses import dataclass
from pathlib import Path

import shapely

from shapely import (
    make_valid,
    unary_union,
)

from app.services.hydrology.hydrology_processing import (
    area_m2,
    validate_polygon,
)


REPAIR_VERSION = "hydrobasins_geometry_repair_v1"

EXPECTED_REPAIR_COUNTS = {
    6: 128,
    8: 370,
}

AREA_LIMIT = 0.1

METHOD_DIFFERENCE_LIMIT = 0.1

BOUND_LIMIT = 0.00000001


@dataclass(frozen=True)
class RepairPlan:

    report_sha256: str

    entries: dict

    def count_for_level(self, level):

        return sum(
            1
            for entry_level, basin_id in self.entries
            if entry_level == level
        )


def geometry_sha256(geometry):

    return hashlib.sha256(
        geometry.wkb
    ).hexdigest()


def load_repair_plan(
    report_path,
    expected_checksums,
):

    raw = Path(report_path).read_bytes()

    report = json.loads(raw)

    if report["report_version"] != (
        "hydrology_geometry_repair_audit_v1"
    ):

        raise ValueError(
            "Unexpected repair audit version."
        )

    if report["shapely_version"] != shapely.__version__:

        raise ValueError(
            "Shapely version changed since repair audit."
        )

    if report["thresholds"] != {
        "area_change_percent": AREA_LIMIT,
        "method_difference_percent": METHOD_DIFFERENCE_LIMIT,
        "bound_change_degrees": BOUND_LIMIT,
    }:

        raise ValueError(
            "Unexpected repair screening thresholds."
        )

    summaries = {
        item["level"]: item
        for item in report["summaries"]
    }

    entries = {}

    for level, expected_count in (
        EXPECTED_REPAIR_COUNTS.items()
    ):

        summary = summaries[level]

        if summary["archive_sha256"] != (
            expected_checksums[level]
        ):

            raise ValueError(
                "Repair report archive checksum mismatch."
            )

        if (
            summary["repair_candidates"]
            != expected_count
            or summary["originally_invalid"]
            != expected_count
            or summary["review_required"] != 0
            or summary["repair_failed"] != 0
            or summary[
                "nonpolygonal_remnants_detected"
            ] != 0
        ):

            raise ValueError(
                "Repair report contains outstanding issues."
            )

    for item in report["feature_reports"]:

        if (
            item["status"] != "repair_candidate"
            or item["proposed_method"] != "linework"
            or item["proposed_geometry_valid"] is not True
        ):

            raise ValueError(
                "Unapproved repair candidate detected."
            )

        key = (
            item["level"],
            item["basin_id"],
        )

        if key in entries:

            raise ValueError(
                "Duplicate repair audit entry."
            )

        entries[key] = item

    plan = RepairPlan(
        report_sha256=hashlib.sha256(raw).hexdigest(),
        entries=entries,
    )

    for level, expected_count in (
        EXPECTED_REPAIR_COUNTS.items()
    ):

        if plan.count_for_level(level) != expected_count:

            raise ValueError(
                "Repair candidate count mismatch."
            )

    if len(entries) != sum(
        EXPECTED_REPAIR_COUNTS.values()
    ):

        raise ValueError(
            "Unexpected additional repair entries."
        )

    return plan


def polygon_components(geometry):

    if geometry.is_empty:

        return [], []

    if geometry.geom_type == "Polygon":

        return [geometry], []

    if geometry.geom_type == "MultiPolygon":

        return list(geometry.geoms), []

    if geometry.geom_type == "GeometryCollection":

        polygons = []

        remnants = []

        for child in geometry.geoms:

            child_polygons, child_remnants = (
                polygon_components(child)
            )

            polygons.extend(child_polygons)

            remnants.extend(child_remnants)

        return polygons, remnants

    return [], [geometry.geom_type]


def make_polygonal_repair(
    geometry,
    method,
):

    result = make_valid(
        geometry,
        method=method,
        keep_collapsed=True,
    )

    polygons, remnants = polygon_components(
        result
    )

    if not polygons or remnants:

        raise ValueError(
            "Repair produced unsupported remnants."
        )

    repaired = unary_union(polygons)

    validate_polygon(repaired)

    return repaired


def repair_if_approved(
    geometry,
    level,
    basin_id,
    plan,
):

    entry = None

    if plan is not None:

        entry = plan.entries.get(
            (level, basin_id)
        )

    if geometry.is_valid:

        if entry is not None:

            raise ValueError(
                "Previously invalid geometry has changed."
            )

        return geometry, None

    if entry is None:

        raise ValueError(
            "Invalid geometry has no approved repair plan."
        )

    original_checksum = geometry_sha256(
        geometry
    )

    if original_checksum != (
        entry["original_geometry_sha256"]
    ):

        raise ValueError(
            "Original geometry checksum mismatch."
        )

    repaired = make_polygonal_repair(
        geometry,
        "linework",
    )

    alternative = make_polygonal_repair(
        geometry,
        "structure",
    )

    repaired_checksum = geometry_sha256(
        repaired
    )

    if repaired_checksum != (
        entry["proposed_geometry_sha256"]
    ):

        raise ValueError(
            "Reproduced geometry checksum mismatch."
        )

    original_area = area_m2(geometry)

    repaired_area = area_m2(repaired)

    alternative_area = area_m2(alternative)

    if original_area <= 0:

        raise ValueError(
            "Invalid original diagnostic area."
        )

    area_change = (
        abs(repaired_area - original_area)
        / original_area
        * 100
    )

    difference_area = area_m2(
        repaired.symmetric_difference(
            alternative
        )
    )

    method_difference = (
        difference_area
        / max(
            repaired_area,
            alternative_area,
            1.0,
        )
        * 100
    )

    bound_change = max(
        abs(before - after)
        for before, after in zip(
            geometry.bounds,
            repaired.bounds,
        )
    )

    if area_change > AREA_LIMIT:

        raise ValueError(
            "Repair area change exceeds threshold."
        )

    if method_difference > METHOD_DIFFERENCE_LIMIT:

        raise ValueError(
            "Repair methods disagree."
        )

    if bound_change > BOUND_LIMIT:

        raise ValueError(
            "Repair changed geometry bounds."
        )

    metadata = {
        "repair_version": REPAIR_VERSION,
        "repair_method": "linework",
        "comparison_method": "structure",
        "repair_report_sha256": plan.report_sha256,
        "original_geometry_sha256": original_checksum,
        "repaired_geometry_sha256": repaired_checksum,
        "original_validity_reason": (
            entry["original_validity_reason"]
        ),
        "original_diagnostic_area_m2": original_area,
        "repaired_area_m2": repaired_area,
        "area_change_percent": area_change,
        "method_difference_percent": method_difference,
        "maximum_bound_change_degrees": bound_change,
        "shapely_version": shapely.__version__,
        "screening_status": "verified_repair",
        "original_archive_preserved": True,
        "ground_truth_validated": False,
    }

    return repaired, metadata
