import numpy as np
import pytest

from rasterio.transform import from_origin

from app.services.terrain.terrain_processing import (
    analyze_field,
    calculate_derivatives,
    circular_aspect_summary,
    summarize_values,
)


STEP = 1 / 3600

TRANSFORM = from_origin(
    77.5,
    10.5,
    STEP,
    STEP,
)


def test_elevation_summary():

    result = summarize_values(
        [100, 110, 120]
    )

    assert result["count"] == 3

    assert result["minimum"] == 100

    assert result["maximum"] == 120

    assert result["mean"] == 110

    assert result["median"] == 110

    assert result["range"] == 20


def test_empty_elevation_summary():

    result = summarize_values(
        [np.nan]
    )

    assert result["count"] == 0

    assert result["mean"] is None


def test_negative_and_zero_elevation_preserved():

    result = summarize_values(
        [-10, 0, 10]
    )

    assert result["minimum"] == -10

    assert result["mean"] == 0

    assert result["count"] == 3


def test_flat_terrain():

    raster = np.full(
        (5, 5),
        100.0,
    )

    slope, aspect = calculate_derivatives(
        raster,
        TRANSFORM,
    )

    assert slope[2, 2] == pytest.approx(0)

    assert np.isnan(
        aspect[2, 2]
    )


def test_eastward_increasing_elevation():

    raster = np.tile(
        np.arange(5) * 10.0,
        (5, 1),
    )

    slope, aspect = calculate_derivatives(
        raster,
        TRANSFORM,
    )

    assert 10 < slope[2, 2] < 30

    assert aspect[2, 2] == pytest.approx(
        270,
        abs=0.01,
    )


def test_northward_increasing_elevation():

    raster = np.tile(
        np.arange(5)[::-1, None] * 10.0,
        (1, 5),
    )

    slope, aspect = calculate_derivatives(
        raster,
        TRANSFORM,
    )

    assert slope[2, 2] > 0

    assert aspect[2, 2] == pytest.approx(
        180,
        abs=0.01,
    )


def test_missing_neighbor_invalidates_slope():

    raster = np.full(
        (5, 5),
        100.0,
    )

    raster[2, 3] = np.nan

    slope, aspect = calculate_derivatives(
        raster,
        TRANSFORM,
    )

    assert np.isnan(
        slope[2, 2]
    )

    assert np.isnan(
        aspect[2, 2]
    )


def test_circular_aspect_wraparound():

    result = circular_aspect_summary(
        [350, 10]
    )

    assert result[
        "mean_direction"
    ] == pytest.approx(
        0,
        abs=0.01,
    )


def test_opposing_aspects_have_no_mean_direction():

    result = circular_aspect_summary(
        [0, 180]
    )

    assert result["mean_direction"] is None


def test_field_clipping():

    raster = np.full(
        (5, 5),
        200.0,
    )

    west = 77.5 + STEP

    east = west + 3 * STEP

    north = 10.5 - STEP

    south = north - 3 * STEP

    geometry = {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }

    result = analyze_field(
        raster,
        TRANSFORM,
        geometry,
    )

    assert result["selected_pixel_count"] == 9

    assert result["elevation"]["mean"] == 200

    assert result["valid_elevation_fraction"] == 1

    assert result["slope_degrees"]["mean"] == 0

    assert result["aspect_degrees"]["count"] == 0


def test_subpixel_field_with_no_selected_centers():

    raster = np.full(
        (5, 5),
        200.0,
    )

    west = 77.5 + STEP * 0.05

    east = 77.5 + STEP * 0.15

    north = 10.5 - STEP * 0.05

    south = 10.5 - STEP * 0.15

    geometry = {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }

    result = analyze_field(
        raster,
        TRANSFORM,
        geometry,
    )

    assert result["selected_pixel_count"] == 0

    assert result["elevation"]["mean"] is None


def test_exact_boundary_centers_excluded():

    from app.services.terrain.terrain_processing import (
        strict_pixel_center_mask,
    )

    transform = from_origin(
        77.5 - STEP / 2,
        10.5 + STEP / 2,
        STEP,
        STEP,
    )

    west = 77.5 + STEP
    east = 77.5 + 5 * STEP
    north = 10.5 - STEP
    south = 10.5 - 5 * STEP

    geometry = {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }

    selected = strict_pixel_center_mask(
        geometry,
        (7, 7),
        transform,
    )

    assert np.count_nonzero(selected) == 9


def test_pixel_selection_stable_across_aligned_windows():

    from app.services.terrain.terrain_processing import (
        strict_pixel_center_mask,
    )

    original = from_origin(
        77.5 - STEP / 2,
        10.5 + STEP / 2,
        STEP,
        STEP,
    )

    shifted = from_origin(
        original.c + STEP + 1e-12,
        original.f - STEP - 1e-12,
        STEP,
        STEP,
    )

    west = 77.5 + STEP
    east = 77.5 + 5 * STEP
    north = 10.5 - STEP
    south = 10.5 - 5 * STEP

    geometry = {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }

    first = strict_pixel_center_mask(
        geometry,
        (7, 7),
        original,
    )

    second = strict_pixel_center_mask(
        geometry,
        (5, 5),
        shifted,
    )

    assert np.array_equal(
        first[1:6, 1:6],
        second,
    )

    assert np.count_nonzero(first) == 9

    assert np.count_nonzero(second) == 9


def test_polygon_hole_pixels_excluded():

    from app.services.terrain.terrain_processing import (
        strict_pixel_center_mask,
    )

    transform = from_origin(
        77.5 - STEP / 2,
        10.5 + STEP / 2,
        STEP,
        STEP,
    )

    outer = [
        [77.5 - STEP / 2, 10.5 + STEP / 2],
        [77.5 + 4.5 * STEP, 10.5 + STEP / 2],
        [77.5 + 4.5 * STEP, 10.5 - 4.5 * STEP],
        [77.5 - STEP / 2, 10.5 - 4.5 * STEP],
        [77.5 - STEP / 2, 10.5 + STEP / 2],
    ]

    hole = [
        [77.5 + 1.5 * STEP, 10.5 - 1.5 * STEP],
        [77.5 + 2.5 * STEP, 10.5 - 1.5 * STEP],
        [77.5 + 2.5 * STEP, 10.5 - 2.5 * STEP],
        [77.5 + 1.5 * STEP, 10.5 - 2.5 * STEP],
        [77.5 + 1.5 * STEP, 10.5 - 1.5 * STEP],
    ]

    selected = strict_pixel_center_mask(
        {
            "type": "Polygon",
            "coordinates": [outer, hole],
        },
        (5, 5),
        transform,
    )

    assert not selected[2, 2]

    assert np.count_nonzero(selected) == 24

