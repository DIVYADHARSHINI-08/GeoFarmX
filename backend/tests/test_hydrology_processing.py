import json

import pytest

from shapely.geometry import (
    Polygon,
    MultiPolygon,
    Point,
    box,
)

from app.services.hydrology.hydrology_processing import (
    BasinFeature,
    analyze_field,
    area_m2,
)


FIELD = box(
    77.495,
    10.495,
    77.505,
    10.505,
)


def make_basin(
    level=6,
    basin_id="4061148830",
    pfaf_id="453802",
    geometry=None,
    **kwargs,
):

    return BasinFeature(
        level=level,
        basin_id=basin_id,
        pfaf_id=pfaf_id,
        geometry=(
            FIELD
            if geometry is None
            else geometry
        ),
        **kwargs,
    )


def make_child(geometry=None):

    return make_basin(
        level=8,
        basin_id="4080000001",
        pfaf_id="45380280",
        geometry=geometry,
    )


def test_positive_field_area():

    assert area_m2(FIELD) > 0


def test_complete_basin_hierarchy():

    analysis = analyze_field(
        FIELD,
        [make_basin(), make_child()],
    )

    assert analysis["status"] == "complete"

    assert all(
        item["status"] == "complete"
        for item in analysis["levels"]
    )

    assert analysis["hierarchy"][0]["status"] == (
        "verified"
    )


def test_complete_field_coverage():

    analysis = analyze_field(
        FIELD,
        [make_basin()],
    )

    assert analysis["levels"][0][
        "combined_coverage_percent"
    ] == pytest.approx(100)


def test_partial_field_coverage():

    geometry = box(
        77.495,
        10.495,
        77.500,
        10.505,
    )

    analysis = analyze_field(
        FIELD,
        [make_basin(geometry=geometry)],
    )

    result = analysis["levels"][0]

    assert result["status"] == "partial"

    assert result[
        "combined_coverage_percent"
    ] == pytest.approx(50)


def test_no_basin_coverage():

    analysis = analyze_field(
        FIELD,
        [],
    )

    assert analysis["status"] == "no_data"

    assert analysis["levels"][0][
        "dominant_basin_id"
    ] is None


def test_boundary_only_intersection():

    geometry = box(
        77.505,
        10.495,
        77.515,
        10.505,
    )

    analysis = analyze_field(
        FIELD,
        [make_basin(geometry=geometry)],
    )

    assert analysis["levels"][0]["basin_count"] == 0


def test_multiple_nonoverlapping_basins():

    left = box(
        77.495,
        10.495,
        77.500,
        10.505,
    )

    right = box(
        77.500,
        10.495,
        77.505,
        10.505,
    )

    analysis = analyze_field(
        FIELD,
        [
            make_basin(geometry=left),
            make_basin(
                basin_id="4061148831",
                pfaf_id="453804",
                geometry=right,
            ),
        ],
    )

    result = analysis["levels"][0]

    assert result["basin_count"] == 2

    assert result["status"] == "complete"

    assert result[
        "combined_coverage_percent"
    ] == pytest.approx(100)


def test_overlapping_basins_not_double_counted():

    analysis = analyze_field(
        FIELD,
        [
            make_basin(),
            make_basin(
                basin_id="4061148831",
                pfaf_id="453804",
            ),
        ],
    )

    result = analysis["levels"][0]

    assert result["status"] == "inconsistent"

    assert result[
        "combined_coverage_percent"
    ] == pytest.approx(100)

    assert result[
        "overlapping_basin_area_m2"
    ] > 0

    assert result["dominant_basin_id"] is None


def test_duplicate_basin_rejected():

    with pytest.raises(
        ValueError,
        match="Duplicate basin",
    ):

        analyze_field(
            FIELD,
            [make_basin(), make_basin()],
        )


def test_invalid_field_rejected():

    with pytest.raises(ValueError):

        analyze_field(
            Point(77.5, 10.5),
            [],
        )


def test_empty_field_rejected():

    with pytest.raises(ValueError):

        analyze_field(
            Polygon(),
            [],
        )


def test_multipolygon_field():

    field = MultiPolygon([
        box(
            77.495,
            10.495,
            77.499,
            10.505,
        ),
        box(
            77.501,
            10.495,
            77.505,
            10.505,
        ),
    ])

    analysis = analyze_field(
        field,
        [make_basin(), make_child()],
    )

    assert analysis["status"] == "complete"


def test_polygon_hole_excluded():

    field = Polygon(
        FIELD.exterior.coords,
        holes=[
            box(
                77.498,
                10.498,
                77.502,
                10.502,
            ).exterior.coords
        ],
    )

    analysis = analyze_field(
        field,
        [make_basin()],
    )

    assert analysis["field_area_m2"] < (
        area_m2(FIELD)
    )

    assert analysis["levels"][0][
        "combined_coverage_percent"
    ] == pytest.approx(100)


def test_missing_parent_preserved():

    analysis = analyze_field(
        FIELD,
        [make_child()],
    )

    assert analysis["hierarchy"][0]["status"] == (
        "unverified"
    )

    assert analysis["hierarchy"][0][
        "parent_basin_id"
    ] is None


def test_invalid_pfaf_code_rejected():

    with pytest.raises(ValueError):

        analyze_field(
            FIELD,
            [make_basin(pfaf_id="123")],
        )


def test_negative_upstream_area_rejected():

    with pytest.raises(ValueError):

        analyze_field(
            FIELD,
            [
                make_basin(
                    upstream_area_km2=-10
                )
            ],
        )


def test_spatially_inconsistent_parent():

    parent = make_basin(
        geometry=box(
            77.495,
            10.495,
            77.500,
            10.505,
        ),
    )

    analysis = analyze_field(
        FIELD,
        [parent, make_child()],
    )

    assert analysis["hierarchy"][0]["status"] == (
        "inconsistent"
    )


def test_json_serializable_analysis():

    analysis = analyze_field(
        FIELD,
        [make_basin(), make_child()],
    )

    assert json.dumps(
        analysis,
        allow_nan=False,
    )


def test_unavailable_attributes_preserved():

    analysis = analyze_field(
        FIELD,
        [make_basin()],
    )

    basin = analysis["levels"][0]["basins"][0]

    assert basin["upstream_area_km2"] is None

    assert basin["sub_basin_area_km2"] is None
