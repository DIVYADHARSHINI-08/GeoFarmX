"""Governed GAEZ v5 native raster acquisition adapter."""

import json
import re

from contextlib import ExitStack
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import numpy as np
import rasterio
import shapely

from pyproj import Transformer
from rasterio.errors import WindowError
from rasterio.features import geometry_window
from shapely.geometry import box, mapping

from .gaez_processing import analyze_gaez_cells


ADAPTER_VERSION = "gaez_adapter_v1"

BUCKET = "fao-gismgr-gaez-v5-data"

VARIABLES = {
    "class_index": "RES05-SIX30AS",
    "continuous_index": "RES05-SXX30AS",
}

PERIODS = {
    "HP8100": "1981-2000",
    "HP0120": "2001-2020",
}

MANAGEMENT = {
    "LRLM": "rainfed_low_input",
    "HRLM": "rainfed_high_input",
    "LILM": "irrigated_low_input",
    "HILM": "irrigated_high_input",
}

RESOLUTION = 1 / 120

MAX_WINDOW_CELLS = 4096


class GAEZAdapterError(ValueError):
    """Invalid or unavailable agricultural raster evidence."""


def validate_scenario(crop, period, management):

    if (
        not isinstance(crop, str)
        or not re.fullmatch(r"[A-Z0-9]{2,12}", crop)
    ):
        raise GAEZAdapterError("Invalid crop code.")

    if period not in PERIODS:
        raise GAEZAdapterError("Unsupported historical period.")

    if management not in MANAGEMENT:
        raise GAEZAdapterError("Unsupported management scenario.")


def build_asset_name(
    indicator,
    crop,
    period,
    management,
):

    validate_scenario(crop, period, management)

    if indicator not in VARIABLES:
        raise GAEZAdapterError("Unsupported indicator.")

    variable = VARIABLES[indicator]

    filename = (
        f"GAEZ-V5.{variable}.{period}."
        f"AGERA5.HIST.{crop}.{management}.tif"
    )

    return (
        f"DATA/GAEZ-V5/MAPSET/{variable}/"
        f"{filename}"
    )


def get_object_metadata(object_name):

    endpoint = (
        "https://storage.googleapis.com/storage/v1/b/"
        + BUCKET
        + "/o?"
        + urlencode({
            "prefix": object_name,
            "maxResults": 5,
            "fields": (
                "nextPageToken,"
                "items(name,size,generation,md5Hash,crc32c)"
            ),
        })
    )

    request = Request(
        endpoint,
        headers={
            "Accept": "application/json",
            "User-Agent": "GeoFarmX-Academic/0.1",
        },
    )

    with urlopen(request, timeout=30) as response:

        raw = response.read(1000001)

    if len(raw) > 1000000:
        raise GAEZAdapterError("Object metadata too large.")

    payload = json.loads(raw)

    matches = [
        item
        for item in payload.get("items", [])
        if item["name"] == object_name
    ]

    if len(matches) != 1:
        raise GAEZAdapterError("Requested raster unavailable.")

    item = matches[0]

    if int(item["size"]) <= 0:
        raise GAEZAdapterError("Invalid source raster size.")

    return item


def resolve_asset_pair(crop, period, management):

    assets = {}

    for indicator in VARIABLES:

        object_name = build_asset_name(
            indicator,
            crop,
            period,
            management,
        )

        metadata = get_object_metadata(object_name)

        assets[indicator] = {
            "object_name": object_name,
            "url": (
                "https://storage.googleapis.com/"
                + BUCKET
                + "/"
                + quote(object_name, safe="/")
            ),
            "size_bytes": int(metadata["size"]),
            "generation": metadata.get("generation"),
            "md5_hash": metadata.get("md5Hash"),
            "crc32c": metadata.get("crc32c"),
        }

    return assets


def validate_field(field):

    if (
        field is None
        or field.is_empty
        or not field.is_valid
        or field.geom_type not in ("Polygon", "MultiPolygon")
    ):
        raise GAEZAdapterError("Invalid field geometry.")

    west, south, east, north = field.bounds

    if (
        west < -180
        or east > 180
        or south < -86
        or north > 86
        or east - west > 180
    ):
        raise GAEZAdapterError("Unsupported field extent.")


def validate_raster(raster, indicator):

    if raster.crs is None or raster.crs.to_epsg() != 4326:
        raise GAEZAdapterError("Unexpected raster CRS.")

    if raster.count != 1:
        raise GAEZAdapterError("Unexpected raster band count.")

    if any(
        abs(value - RESOLUTION) > 1e-10
        for value in raster.res
    ):
        raise GAEZAdapterError("Unexpected raster resolution.")

    grid = raster.transform

    if (
        grid.b != 0
        or grid.d != 0
        or grid.a <= 0
        or grid.e >= 0
    ):
        raise GAEZAdapterError("Unsupported raster grid.")

    expected = {
        "class_index": ("uint8", 0),
        "continuous_index": ("int16", -9),
    }

    dtype, nodata = expected[indicator]

    if raster.dtypes[0] != dtype:
        raise GAEZAdapterError("Unexpected raster data type.")

    if raster.nodata != nodata:
        raise GAEZAdapterError("Unexpected nodata encoding.")

    if raster.scales[0] != 1 or raster.offsets[0] != 0:
        raise GAEZAdapterError("Unexpected raster scaling.")


def read_gaez_windows(
    class_path,
    continuous_path,
    field,
    minimum_valid_fraction=0.8,
):

    validate_field(field)

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:6933",
        always_xy=True,
    )

    def projected_area(geometry):

        return shapely.transform(
            geometry,
            transformer.transform,
            interleaved=False,
        ).area

    field_area = projected_area(field)

    cells = []

    with ExitStack() as stack:

        classes = stack.enter_context(
            rasterio.open(class_path)
        )

        continuous = stack.enter_context(
            rasterio.open(continuous_path)
        )

        validate_raster(classes, "class_index")
        validate_raster(continuous, "continuous_index")

        if (
            classes.crs != continuous.crs
            or classes.transform != continuous.transform
            or classes.shape != continuous.shape
        ):
            raise GAEZAdapterError("Raster grid mismatch.")

        try:

            window = geometry_window(
                classes,
                [mapping(field)],
            )

        except WindowError:

            return {
                "cells": [],
                "analysis": analyze_gaez_cells(
                    [],
                    field_area,
                    minimum_valid_fraction,
                ),
            }

        cell_count = int(window.width * window.height)

        if cell_count > MAX_WINDOW_CELLS:
            raise GAEZAdapterError("Raster window exceeds limit.")

        class_values = classes.read(
            1,
            window=window,
            masked=True,
        )

        index_values = continuous.read(
            1,
            window=window,
            masked=True,
        )

        grid = classes.window_transform(window)

        def raw_value(value):

            if np.ma.is_masked(value):
                return None

            return int(value)

        for row in range(class_values.shape[0]):

            for col in range(class_values.shape[1]):

                x1, y1 = grid * (col, row)
                x2, y2 = grid * (col + 1, row + 1)

                pixel = box(
                    min(x1, x2),
                    min(y1, y2),
                    max(x1, x2),
                    max(y1, y2),
                )

                intersection = field.intersection(pixel)

                if intersection.is_empty or intersection.area <= 0:
                    continue

                area = projected_area(intersection)

                if area <= 0:
                    continue

                cells.append({
                    "native_row": int(window.row_off) + row,
                    "native_column": int(window.col_off) + col,
                    "class_raw": raw_value(
                        class_values[row, col]
                    ),
                    "continuous_index_raw": raw_value(
                        index_values[row, col]
                    ),
                    "intersection_m2": area,
                })

    analysis = analyze_gaez_cells(
        cells,
        field_area,
        minimum_valid_fraction,
    )

    return {
        "cells": cells,
        "analysis": analysis,
    }



def generation_pinned_url(asset):

    generation = asset.get("generation")

    if (
        not isinstance(generation, str)
        or not re.fullmatch(r"[0-9]+", generation)
        or int(generation) <= 0
    ):
        raise GAEZAdapterError(
            "Missing or invalid source object generation."
        )

    url = asset.get("url", "")

    if (
        not url.startswith(
            "https://storage.googleapis.com/" + BUCKET + "/"
        )
        or "?" in url
        or "#" in url
    ):
        raise GAEZAdapterError(
            "Invalid source raster URL."
        )

    return url + "?generation=" + generation


def analyze_remote_gaez(
    field,
    crop,
    period,
    management,
    coordinate_sharing_confirmed=False,
):

    if coordinate_sharing_confirmed is not True:
        raise GAEZAdapterError(
            "External raster access requires confirmation."
        )

    validate_field(field)

    assets = resolve_asset_pair(
        crop,
        period,
        management,
    )

    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_TIMEOUT="60",
    ):

        result = read_gaez_windows(
            "/vsicurl/" + generation_pinned_url(assets["class_index"]),
            "/vsicurl/" + generation_pinned_url(assets["continuous_index"]),
            field,
        )

    result["provenance"] = {
        "source_code": "fao_gaez_v5",
        "provider": "FAO / IIASA",
        "dataset_version": "GAEZ v5",
        "adapter_version": ADAPTER_VERSION,
        "crop_code": crop,
        "reference_period": PERIODS[period],
        "climate_model": "AgERA5",
        "scenario": "historical",
        "management": MANAGEMENT[management],
        "resolution_degrees": RESOLUTION,
        "native_crs": "EPSG:4326",
        "area_crs": "EPSG:6933",
        "licence": "CC BY 4.0",
        "evidence_type": "regional_model_estimate",
        "source_generation_pinned": True,
        "full_source_checksum_verified": False,
        "assets": assets,
    }

    return result
