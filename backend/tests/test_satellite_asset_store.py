"""Automated tests for satellite raster asset storage."""

import copy
import json

import numpy as np
import pytest

from app.services.satellite.satellite_asset_store import (
    SatelliteAssetStore,
    SatelliteAssetError,
    file_checksum,
)


def make_result(publishable=True):

    transform = (
        10.0,
        0.0,
        700000.0,
        0.0,
        -10.0,
        1200000.0,
    )

    scl_transform = (
        20.0,
        0.0,
        700000.0,
        0.0,
        -20.0,
        1200000.0,
    )

    red = np.ma.array(
        np.full(
            (4, 4),
            1300,
            dtype=np.uint16,
        ),
        mask=False,
    )

    nir = np.ma.array(
        np.full(
            (4, 4),
            4000,
            dtype=np.uint16,
        ),
        mask=False,
    )

    scl = np.ma.array(
        np.full(
            (2, 2),
            4,
            dtype=np.uint8,
        ),
        mask=False,
    )

    mask = np.ones(
        (4, 4),
        dtype=bool,
    )

    ndvi = np.full(
        (4, 4),
        0.8 if publishable else np.nan,
        dtype=np.float64,
    )

    def window(data, affine):

        return {
            "data": data,
            "crs": "EPSG:32643",
            "transform": affine,
            "window": {
                "column_offset": 10,
                "row_offset": 20,
                "width": data.shape[1],
                "height": data.shape[0],
            },
        }

    return {
        "analysis": {
            "status": (
                "succeeded"
                if publishable
                else "insufficient_coverage"
            ),
            "publishable": publishable,
            "selected_pixel_count": 16,
            "valid_pixel_count": (
                16 if publishable else 2
            ),
        },
        "provenance": {
            "provider": "Synthetic test fixture",
            "source_support": "native_raster_windows",
            "full_original_asset_downloaded": False,
        },
        "scene": {
            "id": "synthetic_test_scene",
            "collection": "sentinel-2-c1-l2a",
        },
        "source_windows": {
            "red": window(red, transform),
            "nir": window(nir, transform),
            "scl": window(scl, scl_transform),
        },
        "crs": "EPSG:32643",
        "transform": transform,
        "field_mask": mask,
        "aligned_scl": np.full(
            (4, 4),
            4,
            dtype=np.uint8,
        ),
        "ndvi": ndvi,
    }


def test_array_roundtrip(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    original = np.array(
        [[0, 1000], [2000, 65535]],
        dtype=np.uint16,
    )

    reference = store.save_array(original)

    restored = store.load_array(reference)

    np.testing.assert_array_equal(
        original,
        restored,
    )

    assert original.dtype == restored.dtype


def test_content_addressed_deduplication(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    data = np.ones(
        (3, 3),
        dtype=np.uint16,
    )

    first = store.save_array(data)

    second = store.save_array(data)

    assert first == second

    assert len(
        list(tmp_path.rglob("*.npy"))
    ) == 1


def test_asset_checksum(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    path = tmp_path / reference["asset_reference"]

    assert file_checksum(path) == reference["sha256"]


def test_relative_asset_reference(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    assert reference["asset_reference"].startswith(
        "satellite/"
    )

    assert ".." not in reference["asset_reference"]


def test_native_mask_preserved(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    original = np.ma.array(
        [[0, 100], [200, 300]],
        dtype=np.uint16,
        mask=[
            [True, False],
            [False, True],
        ],
    )

    reference = store.save_masked_array(
        original
    )

    restored = store.load_masked_array(
        reference
    )

    np.testing.assert_array_equal(
        original.data,
        restored.data,
    )

    np.testing.assert_array_equal(
        original.mask,
        restored.mask,
    )


def test_ndvi_nan_and_zero_preserved(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    original = np.array([
        [np.nan, 0.0],
        [-0.5, 0.8],
    ])

    restored = store.load_array(
        store.save_array(original)
    )

    np.testing.assert_array_equal(
        original,
        restored,
    )


def test_corrupted_asset_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    path = tmp_path / reference["asset_reference"]

    path.write_bytes(b"corrupted")

    with pytest.raises(SatelliteAssetError):

        store.load_array(reference)


def test_existing_corrupted_asset_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    data = np.ones((2, 2))

    reference = store.save_array(data)

    path = tmp_path / reference["asset_reference"]

    path.write_bytes(b"corrupted")

    with pytest.raises(SatelliteAssetError):

        store.save_array(data)


def test_missing_asset_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    (
        tmp_path / reference["asset_reference"]
    ).unlink()

    with pytest.raises(SatelliteAssetError):

        store.load_array(reference)


def test_invalid_checksum_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    with pytest.raises(SatelliteAssetError):

        store.verify_array({
            "sha256": "../invalid",
        })


def test_untrusted_reference_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    reference["asset_reference"] = "../external.npy"

    with pytest.raises(SatelliteAssetError):

        store.load_array(reference)


def test_wrong_shape_metadata_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    reference = store.save_array(
        np.ones((2, 2))
    )

    reference["shape"] = [4, 4]

    with pytest.raises(SatelliteAssetError):

        store.load_array(reference)


def test_object_array_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    data = np.array(
        [["invalid"]],
        dtype=object,
    )

    with pytest.raises(SatelliteAssetError):

        store.save_array(data)


def test_successful_satellite_manifest(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result()
    )

    assert manifest["ndvi_publishable"] is True

    assert manifest["ndvi"] is not None

    assert store.verify_manifest(manifest)


def test_source_window_dimensions_preserved(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result()
    )

    red = manifest["source_windows"]["red"]

    scl = manifest["source_windows"]["scl"]

    assert red["native_window"]["width"] == 4

    assert scl["native_window"]["width"] == 2

    assert red["affine_transform"][0] == 10

    assert scl["affine_transform"][0] == 20


def test_source_crs_preserved(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result()
    )

    assert manifest["derived_grid"]["crs"] == (
        "EPSG:32643"
    )


def test_nonpublishable_ndvi_withheld(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result(publishable=False)
    )

    assert manifest["ndvi_publishable"] is False

    assert manifest["ndvi"] is None

    assert len(manifest["source_windows"]) == 3

    assert store.verify_manifest(manifest)


def test_missing_source_window_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    del result["source_windows"]["scl"]

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_native_window_dimension_mismatch(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["source_windows"]["red"]["window"][
        "width"
    ] = 10

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_invalid_ndvi_range_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["ndvi"][0, 0] = 1.5

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_ndvi_outside_field_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["field_mask"][0, 0] = False

    result["analysis"]["selected_pixel_count"] = 15

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_inconsistent_valid_pixel_count_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["analysis"]["valid_pixel_count"] = 10

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_inconsistent_grid_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["source_windows"]["nir"]["crs"] = (
        "EPSG:4326"
    )

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_full_original_asset_claim_rejected(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    result = make_result()

    result["provenance"][
        "full_original_asset_downloaded"
    ] = True

    with pytest.raises(SatelliteAssetError):

        store.save_result(result)


def test_manifest_json_serializable(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result()
    )

    content = json.dumps(
        manifest,
        allow_nan=False,
        sort_keys=True,
    )

    assert json.loads(content) == manifest


def test_manifest_integrity_failure(tmp_path):

    store = SatelliteAssetStore(tmp_path)

    manifest = store.save_result(
        make_result()
    )

    corrupted = copy.deepcopy(manifest)

    corrupted["source_windows"]["red"]["raster"][
        "data"
    ]["sha256"] = "0" * 64

    with pytest.raises(SatelliteAssetError):

        store.verify_manifest(corrupted)
