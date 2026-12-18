import numpy as np
import pytest
import rasterio

from rasterio.transform import from_origin
from shapely.geometry import box, Point

from app.services.agriculture import gaez_adapter

from app.services.agriculture.gaez_adapter import (
    GAEZAdapterError,
    analyze_remote_gaez,
    build_asset_name,
    read_gaez_windows,
    resolve_asset_pair,
    validate_scenario,
)


@pytest.fixture
def raster_pair(tmp_path):

    resolution = 1 / 120

    grid = from_origin(
        77.5,
        10.5,
        resolution,
        resolution,
    )

    class_path = tmp_path / "classes.tif"
    index_path = tmp_path / "index.tif"

    for path, values, dtype, nodata in (
        (
            class_path,
            [[5, 5], [4, 4]],
            "uint8",
            0,
        ),
        (
            index_path,
            [[2833, 2833], [4389, 4389]],
            "int16",
            -9,
        ),
    ):

        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype=dtype,
            crs="EPSG:4326",
            transform=grid,
            nodata=nodata,
        ) as dataset:

            dataset.write(
                np.array(values, dtype=dtype),
                1,
            )

    field = box(
        77.5,
        10.5 - 2 * resolution,
        77.5 + 2 * resolution,
        10.5,
    )

    return class_path, index_path, field


def test_verified_class_asset_name():

    name = build_asset_name(
        "class_index",
        "ALF",
        "HP0120",
        "LRLM",
    )

    assert name.endswith(
        "GAEZ-V5.RES05-SIX30AS."
        "HP0120.AGERA5.HIST.ALF.LRLM.tif"
    )


def test_verified_continuous_asset_name():

    name = build_asset_name(
        "continuous_index",
        "ALF",
        "HP0120",
        "LRLM",
    )

    assert "RES05-SXX30AS" in name


@pytest.mark.parametrize(
    "management",
    ["LRLM", "HRLM", "LILM", "HILM"],
)
def test_supported_management(management):

    validate_scenario(
        "ALF",
        "HP0120",
        management,
    )


@pytest.mark.parametrize(
    "crop",
    ["../ALF", "alf", "", "ALF/TEST"],
)
def test_invalid_crop_code(crop):

    with pytest.raises(GAEZAdapterError):

        validate_scenario(
            crop,
            "HP0120",
            "LRLM",
        )


def test_unknown_period():

    with pytest.raises(GAEZAdapterError):

        validate_scenario(
            "ALF",
            "2050",
            "LRLM",
        )


def test_unknown_management():

    with pytest.raises(GAEZAdapterError):

        validate_scenario(
            "ALF",
            "HP0120",
            "INVALID",
        )


def test_asset_pair_resolution(monkeypatch):

    def fake_metadata(name):

        return {
            "name": name,
            "size": "12345",
            "generation": "1",
        }

    monkeypatch.setattr(
        gaez_adapter,
        "get_object_metadata",
        fake_metadata,
    )

    assets = resolve_asset_pair(
        "ALF",
        "HP0120",
        "LRLM",
    )

    assert len(assets) == 2

    assert assets["class_index"]["size_bytes"] == 12345


def test_native_spatial_processing(raster_pair):

    class_path, index_path, field = raster_pair

    result = read_gaez_windows(
        class_path,
        index_path,
        field,
    )

    analysis = result["analysis"]

    assert analysis["status"] == "succeeded"
    assert analysis["native_cell_count"] == 4

    assert analysis["valid_area_fraction"] == (
        pytest.approx(1.0)
    )

    assert analysis["summary"]["weighted_index_0_100"] == (
        pytest.approx(36.11, abs=0.01)
    )


def test_partial_raster_coverage(raster_pair):

    class_path, index_path, field = raster_pair

    west, south, east, north = field.bounds

    larger_field = box(
        west,
        south,
        east + (east - west),
        north,
    )

    result = read_gaez_windows(
        class_path,
        index_path,
        larger_field,
    )

    assert result["analysis"]["valid_area_fraction"] == (
        pytest.approx(0.5, abs=0.001)
    )

    assert result["analysis"]["summary"] is None


def test_outside_raster_coverage(raster_pair):

    class_path, index_path, _ = raster_pair

    result = read_gaez_windows(
        class_path,
        index_path,
        box(70, 10, 70.01, 10.01),
    )

    assert result["analysis"]["status"] == "no_data"


def test_invalid_geometry(raster_pair):

    class_path, index_path, _ = raster_pair

    with pytest.raises(GAEZAdapterError):

        read_gaez_windows(
            class_path,
            index_path,
            Point(77.5, 10.5),
        )


def test_grid_mismatch(raster_pair):

    class_path, index_path, field = raster_pair

    with rasterio.open(index_path, "r+") as dataset:

        dataset.transform = from_origin(
            78,
            10.5,
            1 / 120,
            1 / 120,
        )

    with pytest.raises(GAEZAdapterError):

        read_gaez_windows(
            class_path,
            index_path,
            field,
        )


def test_external_access_requires_confirmation():

    with pytest.raises(GAEZAdapterError):

        analyze_remote_gaez(
            box(77.495, 10.495, 77.505, 10.505),
            "ALF",
            "HP0120",
            "LRLM",
        )
