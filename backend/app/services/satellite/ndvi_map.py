"""
GeoFarmX georeferenced NDVI map visualization.

Generates an RGBA PNG from a verified, publishable
satellite NDVI raster without modifying original assets.

Map reprojection is for visualization only.
"""

import base64
import hashlib
import json
import math
import re
import struct
import zlib

from pathlib import Path

import numpy as np

from rasterio.crs import CRS

from rasterio.transform import (
    Affine,
    array_bounds,
    from_bounds,
)

from rasterio.warp import (
    Resampling,
    calculate_default_transform,
    reproject,
    transform_bounds,
)

from app.services.satellite.satellite_asset_store import (
    SatelliteAssetStore,
    SatelliteAssetError,
)


VISUALIZATION_VERSION = "ndvi_map_v1"

MAX_DISPLAY_DIMENSION = 1024

DISPLAY_CRS = "EPSG:3857"

SOURCE_CODE = "sentinel2_l2a"


NDVI_LEGEND = [
    {
        "minimum": -1.0,
        "maximum": -0.2,
        "color": "#a64e37",
    },
    {
        "minimum": -0.2,
        "maximum": 0.0,
        "color": "#d28d51",
    },
    {
        "minimum": 0.0,
        "maximum": 0.2,
        "color": "#dfc27d",
    },
    {
        "minimum": 0.2,
        "maximum": 0.4,
        "color": "#b8bd69",
    },
    {
        "minimum": 0.4,
        "maximum": 0.6,
        "color": "#72ad58",
    },
    {
        "minimum": 0.6,
        "maximum": 0.8,
        "color": "#358c4a",
    },
    {
        "minimum": 0.8,
        "maximum": 1.0,
        "color": "#17683b",
    },
]


class NDVIMapError(RuntimeError):
    """NDVI visualization or integrity failure."""


def hex_to_rgb(value):

    value = value.lstrip("#")

    return tuple(
        int(value[index:index + 2], 16)
        for index in (0, 2, 4)
    )


def colorize_ndvi(ndvi):

    ndvi = np.asarray(
        ndvi,
        dtype=np.float64,
    )

    if ndvi.ndim != 2 or ndvi.size == 0:

        raise NDVIMapError(
            "NDVI raster must be two-dimensional."
        )

    if np.isinf(ndvi).any():

        raise NDVIMapError(
            "Infinite NDVI values are not permitted."
        )

    valid = np.isfinite(ndvi)

    if np.any(
        (ndvi[valid] < -1)
        | (ndvi[valid] > 1)
    ):

        raise NDVIMapError(
            "NDVI values exceed the valid range."
        )

    rgba = np.zeros(
        (*ndvi.shape, 4),
        dtype=np.uint8,
    )

    for index, definition in enumerate(
        NDVI_LEGEND
    ):

        if index == len(NDVI_LEGEND) - 1:

            selected = (
                valid
                & (ndvi >= definition["minimum"])
                & (ndvi <= definition["maximum"])
            )

        else:

            selected = (
                valid
                & (ndvi >= definition["minimum"])
                & (ndvi < definition["maximum"])
            )

        rgba[selected, :3] = hex_to_rgb(
            definition["color"]
        )

        rgba[selected, 3] = 255

    return rgba


def png_chunk(chunk_type, data):

    content = chunk_type + data

    return (
        struct.pack(">I", len(data))
        + content
        + struct.pack(
            ">I",
            zlib.crc32(content) & 0xffffffff,
        )
    )


def encode_rgba_png(rgba):

    rgba = np.asarray(rgba)

    if (
        rgba.ndim != 3
        or rgba.shape[2] != 4
        or rgba.dtype != np.uint8
    ):

        raise NDVIMapError(
            "Invalid RGBA image."
        )

    height, width, _ = rgba.shape

    if (
        height < 1
        or width < 1
        or height > MAX_DISPLAY_DIMENSION
        or width > MAX_DISPLAY_DIMENSION
    ):

        raise NDVIMapError(
            "Invalid display image dimensions."
        )

    header = struct.pack(
        ">IIBBBBB",
        width,
        height,
        8,
        6,
        0,
        0,
        0,
    )

    raw = b"".join(
        b"\x00" + row.tobytes()
        for row in rgba
    )

    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", header)
        + png_chunk(
            b"IDAT",
            zlib.compress(raw),
        )
        + png_chunk(b"IEND", b"")
    )


def render_ndvi_map(
    ndvi,
    field_mask,
    source_crs,
    source_transform,
):

    ndvi = np.asarray(ndvi)

    field_mask = np.asarray(field_mask)

    if (
        ndvi.ndim != 2
        or ndvi.size == 0
        or ndvi.dtype.kind != "f"
        or field_mask.dtype != np.dtype(bool)
        or field_mask.shape != ndvi.shape
    ):

        raise NDVIMapError(
            "NDVI and field mask grid mismatch."
        )

    if np.isinf(ndvi).any():

        raise NDVIMapError(
            "Infinite NDVI values detected."
        )

    valid = np.isfinite(ndvi)

    if not valid.any():

        raise NDVIMapError(
            "No usable NDVI raster pixels."
        )

    if np.any(valid & ~field_mask):

        raise NDVIMapError(
            "NDVI pixels exist outside the field."
        )

    if np.any(
        (ndvi[valid] < -1)
        | (ndvi[valid] > 1)
    ):

        raise NDVIMapError(
            "NDVI raster contains invalid values."
        )

    source_crs = CRS.from_user_input(
        source_crs
    )

    coefficients = tuple(source_transform)[:6]

    if (
        len(coefficients) != 6
        or not np.isfinite(coefficients).all()
    ):

        raise NDVIMapError(
            "Invalid source affine transform."
        )

    transform = Affine(
        *coefficients
    )

    height, width = ndvi.shape

    bounds = array_bounds(
        height,
        width,
        transform,
    )

    target_transform, target_width, target_height = (
        calculate_default_transform(
            source_crs,
            DISPLAY_CRS,
            width,
            height,
            *bounds,
        )
    )

    if target_width < 1 or target_height < 1:

        raise NDVIMapError(
            "Invalid reprojected raster dimensions."
        )

    factor = max(
        target_width / MAX_DISPLAY_DIMENSION,
        target_height / MAX_DISPLAY_DIMENSION,
        1.0,
    )

    if factor > 1:

        target_bounds = array_bounds(
            target_height,
            target_width,
            target_transform,
        )

        target_width = max(
            1,
            math.ceil(target_width / factor),
        )

        target_height = max(
            1,
            math.ceil(target_height / factor),
        )

        target_transform = from_bounds(
            *target_bounds,
            target_width,
            target_height,
        )

    destination = np.full(
        (target_height, target_width),
        np.nan,
        dtype=np.float64,
    )

    reproject(
        source=ndvi,
        destination=destination,
        src_transform=transform,
        src_crs=source_crs,
        src_nodata=np.nan,
        dst_transform=target_transform,
        dst_crs=DISPLAY_CRS,
        dst_nodata=np.nan,
        resampling=Resampling.nearest,
        init_dest_nodata=True,
    )

    if not np.isfinite(destination).any():

        raise NDVIMapError(
            "No usable NDVI pixels after map reprojection."
        )

    rgba = colorize_ndvi(
        destination
    )

    png = encode_rgba_png(
        rgba
    )

    projected_bounds = array_bounds(
        target_height,
        target_width,
        target_transform,
    )

    west, south, east, north = transform_bounds(
        DISPLAY_CRS,
        "EPSG:4326",
        *projected_bounds,
    )

    if not (
        np.isfinite(
            [west, south, east, north]
        ).all()
        and -180 <= west < east <= 180
        and -85.051129 <= south < north <= 85.051129
    ):

        raise NDVIMapError(
            "Raster bounds are unsuitable for Leaflet."
        )

    return {
        "visualization_version": VISUALIZATION_VERSION,
        "image_format": "image/png",
        "image_base64": base64.b64encode(
            png
        ).decode("ascii"),
        "image_sha256": hashlib.sha256(
            png
        ).hexdigest(),
        "width": target_width,
        "height": target_height,
        "display_crs": DISPLAY_CRS,
        "source_crs": source_crs.to_string(),
        "resampling": "nearest",
        "bounds": {
            "west": west,
            "south": south,
            "east": east,
            "north": north,
        },
        "legend": NDVI_LEGEND,
        "nodata_transparent": True,
        "visualization_only": True,
    }


def build_ndvi_map(
    asset_root,
    acquisition,
    observation,
):

    root = Path(asset_root).resolve()

    metadata = (
        observation.processing_metadata
        or {}
    )

    if (
        acquisition.status != "succeeded"
        or acquisition.source_code_snapshot != SOURCE_CODE
        or observation.variable_code_snapshot != "ndvi"
        or observation.value_status != "present"
        or observation.quality_status == "poor"
        or metadata.get("publishable") is not True
        or observation.numeric_value is None
    ):

        raise NDVIMapError(
            "A publishable NDVI observation is required."
        )

    digest = acquisition.payload_sha256

    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):

        raise NDVIMapError(
            "Invalid acquisition manifest checksum."
        )

    expected_reference = (
        f"sha256/{digest}.json"
    )

    if acquisition.asset_reference != expected_reference:

        raise NDVIMapError(
            "Invalid acquisition manifest reference."
        )

    path = (
        root / expected_reference
    ).resolve()

    if not path.is_relative_to(root):

        raise NDVIMapError(
            "Untrusted manifest path."
        )

    try:

        payload = path.read_bytes()

        if hashlib.sha256(
            payload
        ).hexdigest() != digest:

            raise NDVIMapError(
                "Acquisition manifest checksum mismatch."
            )

        document = json.loads(payload)

        if document["schema_version"] != (
            "satellite-acquisition-v1"
        ):

            raise NDVIMapError(
                "Unexpected satellite manifest version."
            )

        data = document["data"]

        if (
            data["source_code"] != SOURCE_CODE
            or data["boundary_id"]
            != str(acquisition.field_boundary_id)
        ):

            raise NDVIMapError(
                "Satellite manifest boundary mismatch."
            )

        manifest = data["manifest"]

        if (
            manifest["ndvi_publishable"] is not True
            or manifest["analysis"]["scene_id"]
            != metadata["scene_id"]
            or manifest["ndvi"] != metadata["ndvi_asset"]
            or manifest["derived_grid"]
            != metadata["derived_grid"]
        ):

            raise NDVIMapError(
                "Satellite raster provenance mismatch."
            )

        store = SatelliteAssetStore(root)

        ndvi = store.load_array(
            manifest["ndvi"]
        )

        field_mask = store.load_array(
            manifest["field_mask"]
        )

        grid = manifest["derived_grid"]

        if list(ndvi.shape) != grid["shape"]:

            raise NDVIMapError(
                "NDVI raster dimensions do not match metadata."
            )

        valid = ndvi[
            np.isfinite(ndvi)
        ]

        if (
            valid.size == 0
            or valid.size != metadata["valid_pixel_count"]
            or not math.isclose(
                float(valid.mean()),
                observation.numeric_value,
                rel_tol=1e-9,
                abs_tol=1e-9,
            )
        ):

            raise NDVIMapError(
                "NDVI raster and stored observation disagree."
            )

        visual = render_ndvi_map(
            ndvi,
            field_mask,
            grid["crs"],
            grid["affine_transform"],
        )

        return {
            **visual,
            "acquisition_id": str(acquisition.id),
            "field_boundary_id": str(
                acquisition.field_boundary_id
            ),
            "scene_id": metadata["scene_id"],
            "collection": metadata["collection"],
            "acquisition_time": (
                observation.valid_from.isoformat()
                if observation.valid_from
                else None
            ),
            "native_resolution_m": (
                observation.spatial_resolution_m
            ),
            "attribution": manifest[
                "provenance"
            ]["attribution"],
            "source_manifest_sha256": digest,
        }

    except NDVIMapError:

        raise

    except (
        SatelliteAssetError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
        OverflowError,
    ) as exc:

        raise NDVIMapError(
            "Unable to verify or visualize the NDVI raster."
        ) from exc
