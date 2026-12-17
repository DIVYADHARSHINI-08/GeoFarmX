"""NDVI raster visualization tests."""

import base64
import struct
import zlib

import numpy as np
import pytest

from app.services.satellite.ndvi_map import (
    NDVIMapError,
    colorize_ndvi,
    encode_rgba_png,
    render_ndvi_map,
    hex_to_rgb,
    NDVI_LEGEND,
)


TRANSFORM = (
    10.0,
    0.0,
    8000000.0,
    0.0,
    -10.0,
    1200000.0,
)


def make_raster():

    return np.array(
        [
            [0.8, 0.7, 0.6],
            [0.4, np.nan, 0.2],
            [0.0, -0.3, 0.9],
        ],
        dtype=np.float64,
    )


def test_valid_colorized_shape():

    rgba = colorize_ndvi(
        make_raster()
    )

    assert rgba.shape == (3, 3, 4)

    assert rgba.dtype == np.uint8


def test_missing_pixels_transparent():

    rgba = colorize_ndvi(
        make_raster()
    )

    assert rgba[1, 1, 3] == 0


def test_zero_ndvi_opaque():

    rgba = colorize_ndvi(
        np.array([[0.0]])
    )

    assert rgba[0, 0, 3] == 255


def test_negative_ndvi_preserved():

    rgba = colorize_ndvi(
        np.array([[-0.3]])
    )

    assert tuple(rgba[0, 0, :3]) == (
        hex_to_rgb(NDVI_LEGEND[0]["color"])
    )

    assert rgba[0, 0, 3] == 255


def test_positive_ndvi_limit():

    rgba = colorize_ndvi(
        np.array([[1.0]])
    )

    assert rgba[0, 0, 3] == 255

    assert tuple(rgba[0, 0, :3]) == (
        hex_to_rgb(NDVI_LEGEND[-1]["color"])
    )


def test_invalid_ndvi_rejected():

    with pytest.raises(NDVIMapError):

        colorize_ndvi(
            np.array([[1.5]])
        )


def test_infinite_ndvi_rejected():

    with pytest.raises(NDVIMapError):

        colorize_ndvi(
            np.array([[np.inf]])
        )


def test_png_signature():

    rgba = colorize_ndvi(
        make_raster()
    )

    payload = encode_rgba_png(
        rgba
    )

    assert payload.startswith(
        b"\x89PNG\r\n\x1a\n"
    )

    width, height = struct.unpack(
        ">II",
        payload[16:24],
    )

    assert width == 3

    assert height == 3


def test_png_preserves_alpha():

    rgba = colorize_ndvi(
        make_raster()
    )

    payload = encode_rgba_png(
        rgba
    )

    position = 8

    compressed = b""

    while position < len(payload):

        size = struct.unpack(
            ">I",
            payload[position:position + 4],
        )[0]

        kind = payload[
            position + 4:position + 8
        ]

        content = payload[
            position + 8:position + 8 + size
        ]

        if kind == b"IDAT":

            compressed += content

        position += size + 12

    raw = zlib.decompress(
        compressed
    )

    rows = np.frombuffer(
        raw,
        dtype=np.uint8,
    ).reshape(3, 13)

    restored = rows[:, 1:].reshape(
        3, 3, 4
    )

    np.testing.assert_array_equal(
        restored,
        rgba,
    )


def test_georeferenced_visualization():

    raster = make_raster()

    result = render_ndvi_map(
        raster,
        np.ones(raster.shape, dtype=bool),
        "EPSG:3857",
        TRANSFORM,
    )

    assert result["display_crs"] == "EPSG:3857"

    assert result["resampling"] == "nearest"

    assert result["visualization_only"] is True

    assert result["nodata_transparent"] is True

    assert result["bounds"]["west"] < (
        result["bounds"]["east"]
    )

    assert result["bounds"]["south"] < (
        result["bounds"]["north"]
    )

    assert base64.b64decode(
        result["image_base64"]
    ).startswith(b"\x89PNG")


def test_field_mask_protection():

    raster = make_raster()

    mask = np.ones(
        raster.shape,
        dtype=bool,
    )

    mask[0, 0] = False

    with pytest.raises(NDVIMapError):

        render_ndvi_map(
            raster,
            mask,
            "EPSG:3857",
            TRANSFORM,
        )


def test_all_missing_raster_rejected():

    raster = np.full(
        (3, 3),
        np.nan,
    )

    with pytest.raises(NDVIMapError):

        render_ndvi_map(
            raster,
            np.ones(raster.shape, dtype=bool),
            "EPSG:3857",
            TRANSFORM,
        )


def test_original_values_not_modified():

    raster = make_raster()

    original = raster.copy()

    render_ndvi_map(
        raster,
        np.ones(raster.shape, dtype=bool),
        "EPSG:3857",
        TRANSFORM,
    )

    np.testing.assert_array_equal(
        raster,
        original,
    )
