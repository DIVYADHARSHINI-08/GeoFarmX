"""Regression tests for controlled HydroBASINS geometry repairs."""

import json

import pytest
import shapely

from shapely.geometry import Polygon, box

from shapely.validation import explain_validity

from app.services.hydrology.hydrobasins_geometry_repair import (
    RepairPlan,
    geometry_sha256,
    load_repair_plan,
    make_polygonal_repair,
    repair_if_approved,
)


BASIN_ID = "4061148830"


def invalid_polygon():

    # Two polygonal lobes touching at a vertex.
    # The original ring is invalid, but both
    # repair methods should preserve the area.

    return Polygon([
        (0, 0),
        (1, 0),
        (1, 1),
        (0, 1),
        (0, 0),
        (-1, 0),
        (-1, -1),
        (0, -1),
        (0, 0),
    ])


def make_plan(geometry):

    repaired = make_polygonal_repair(
        geometry,
        "linework",
    )

    return RepairPlan(
        report_sha256="a" * 64,
        entries={
            (6, BASIN_ID): {
                "original_geometry_sha256": (
                    geometry_sha256(geometry)
                ),
                "proposed_geometry_sha256": (
                    geometry_sha256(repaired)
                ),
                "original_validity_reason": (
                    explain_validity(geometry)
                ),
            },
        },
    )


def test_valid_geometry_unchanged():

    geometry = box(0, 0, 1, 1)

    result, metadata = repair_if_approved(
        geometry,
        6,
        BASIN_ID,
        None,
    )

    assert result.equals_exact(
        geometry,
        0,
    )

    assert metadata is None


def test_invalid_geometry_requires_approval():

    geometry = invalid_polygon()

    assert not geometry.is_valid

    with pytest.raises(
        ValueError,
        match="no approved repair plan",
    ):

        repair_if_approved(
            geometry,
            6,
            BASIN_ID,
            None,
        )


def test_approved_geometry_repaired():

    geometry = invalid_polygon()

    plan = make_plan(geometry)

    result, metadata = repair_if_approved(
        geometry,
        6,
        BASIN_ID,
        plan,
    )

    assert result.is_valid

    assert not result.is_empty

    assert metadata["screening_status"] == (
        "verified_repair"
    )

    assert metadata["repair_method"] == "linework"

    assert metadata["ground_truth_validated"] is False

    assert metadata["area_change_percent"] <= 0.1

    assert metadata["method_difference_percent"] <= 0.1


def test_original_checksum_mismatch_rejected():

    geometry = invalid_polygon()

    plan = make_plan(geometry)

    plan.entries[(6, BASIN_ID)][
        "original_geometry_sha256"
    ] = "0" * 64

    with pytest.raises(
        ValueError,
        match="Original geometry checksum mismatch",
    ):

        repair_if_approved(
            geometry,
            6,
            BASIN_ID,
            plan,
        )


def test_repaired_checksum_mismatch_rejected():

    geometry = invalid_polygon()

    plan = make_plan(geometry)

    plan.entries[(6, BASIN_ID)][
        "proposed_geometry_sha256"
    ] = "0" * 64

    with pytest.raises(
        ValueError,
        match="Reproduced geometry checksum mismatch",
    ):

        repair_if_approved(
            geometry,
            6,
            BASIN_ID,
            plan,
        )


def test_changed_original_geometry_rejected():

    plan = make_plan(
        invalid_polygon()
    )

    with pytest.raises(
        ValueError,
        match="Previously invalid geometry has changed",
    ):

        repair_if_approved(
            box(0, 0, 1, 1),
            6,
            BASIN_ID,
            plan,
        )


def test_nonpolygonal_repair_rejected():

    collapsed = Polygon([
        (0, 0),
        (1, 0),
        (2, 0),
        (0, 0),
    ])

    with pytest.raises(
        ValueError,
        match="unsupported remnants",
    ):

        make_polygonal_repair(
            collapsed,
            "linework",
        )


def test_repair_plan_level_count():

    plan = make_plan(
        invalid_polygon()
    )

    assert plan.count_for_level(6) == 1

    assert plan.count_for_level(8) == 0


def test_unexpected_report_version_rejected(
    tmp_path,
):

    path = tmp_path / "report.json"

    path.write_text(
        json.dumps({
            "report_version": "unsupported_version",
        }),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Unexpected repair audit version",
    ):

        load_repair_plan(
            path,
            {},
        )


def test_changed_shapely_version_rejected(
    tmp_path,
):

    path = tmp_path / "report.json"

    path.write_text(
        json.dumps({
            "report_version": (
                "hydrology_geometry_repair_audit_v1"
            ),
            "shapely_version": (
                shapely.__version__ + "-different"
            ),
        }),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Shapely version changed",
    ):

        load_repair_plan(
            path,
            {},
        )
