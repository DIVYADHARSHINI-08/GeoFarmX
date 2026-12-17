"""
GeoFarmX Copernicus GLO-30 acquisition adapter.

Downloads original public DEM GeoTIFFs into caller-managed
staging storage. Does not modify database records.
"""

from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import math

import httpx
import numpy as np
import rasterio

from pyproj import CRS

from rasterio.features import bounds, is_valid_geom
from rasterio.merge import merge

from app.services.terrain.terrain_processing import (
    analyze_field,
)


DEM_ENDPOINT = (
    "https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com"
)

SOURCE_CODE = "copernicus_dem_glo30"

NATIVE_RESOLUTION_DEGREES = 1 / 3600

MAX_TILE_BYTES = 120 * 1024 * 1024

MAX_TILES = 4

MAX_ANALYSIS_PIXELS = 1_000_000


class TerrainAcquisitionError(RuntimeError):

    pass


@dataclass(frozen=True)
class TerrainTile:

    tile_id: str

    url: str

    path: Path

    checksum: str

    size_bytes: int


def tile_name(latitude_degree, longitude_degree):

    if not (
        -50 <= latitude_degree < 50
        and -180 <= longitude_degree < 180
    ):

        raise TerrainAcquisitionError(
            "Tile outside current supported DEM domain."
        )

    northing = (
        f"{'N' if latitude_degree >= 0 else 'S'}"
        f"{abs(latitude_degree):02d}"
        "_00"
    )

    easting = (
        f"{'E' if longitude_degree >= 0 else 'W'}"
        f"{abs(longitude_degree):03d}"
        "_00"
    )

    return (
        f"Copernicus_DSM_COG_10_"
        f"{northing}_{easting}_DEM"
    )


def plan_acquisition(geometry):

    if (
        geometry.get("type") not in {
            "Polygon",
            "MultiPolygon",
        }
        or not is_valid_geom(geometry)
    ):

        raise TerrainAcquisitionError(
            "Expected valid polygonal field geometry."
        )

    west, south, east, north = bounds(geometry)

    if not all(
        math.isfinite(value)
        for value in (
            west, south, east, north
        )
    ):

        raise TerrainAcquisitionError(
            "Nonfinite field bounds."
        )

    if not (
        -180 < west < east < 180
        and -50 < south < north < 50
    ):

        raise TerrainAcquisitionError(
            "Field outside currently supported DEM domain."
        )

    step = NATIVE_RESOLUTION_DEGREES

    half = step / 2

    # Align to the original COG lattice and retain a
    # one-pixel surrounding derivative buffer.

    left = (
        math.floor((west + half) / step) - 1
    ) * step - half

    right = (
        math.ceil((east + half) / step) + 1
    ) * step - half

    bottom = (
        math.floor((south - half) / step) - 1
    ) * step + half

    top = (
        math.ceil((north - half) / step) + 1
    ) * step + half

    width = round(
        (right - left) / step
    )

    height = round(
        (top - bottom) / step
    )

    if (
        width <= 0
        or height <= 0
        or width * height > MAX_ANALYSIS_PIXELS
    ):

        raise TerrainAcquisitionError(
            "Field exceeds terrain analysis window limit."
        )

    epsilon = 1e-9

    min_lon = math.floor(
        left + half + epsilon
    )

    max_lon = math.floor(
        right + half - epsilon
    )

    min_lat = math.floor(
        bottom - half + epsilon
    )

    max_lat = math.floor(
        top - half - epsilon
    )

    tiles = [
        tile_name(latitude, longitude)
        for latitude in range(
            min_lat,
            max_lat + 1,
        )
        for longitude in range(
            min_lon,
            max_lon + 1,
        )
    ]

    if len(tiles) > MAX_TILES:

        raise TerrainAcquisitionError(
            "Terrain acquisition exceeds tile limit."
        )

    return {
        "bounds": (
            left,
            bottom,
            right,
            top,
        ),
        "tiles": tiles,
        "width": width,
        "height": height,
    }


class CopernicusDEMAdapter:

    def __init__(self, client: httpx.Client):

        self.client = client

    def _download_tile(
        self,
        tile_id,
        directory,
    ):

        url = (
            f"{DEM_ENDPOINT}/"
            f"{tile_id}/{tile_id}.tif"
        )

        path = Path(directory) / f"{tile_id}.tif"

        partial = path.with_suffix(".part")

        digest = sha256()

        size = 0

        if path.exists() or partial.exists():

            raise TerrainAcquisitionError(
                "Terrain staging file already exists."
            )

        try:

            with self.client.stream(
                "GET",
                url,
                follow_redirects=False,
            ) as response:

                if response.status_code in {
                    403,
                    404,
                }:

                    raise TerrainAcquisitionError(
                        f"Public DEM tile unavailable: {tile_id}"
                    )

                response.raise_for_status()

                with partial.open("xb") as file:

                    for chunk in response.iter_bytes():

                        size += len(chunk)

                        if size > MAX_TILE_BYTES:

                            raise TerrainAcquisitionError(
                                "DEM tile exceeds download limit."
                            )

                        digest.update(chunk)

                        file.write(chunk)

            if size == 0:

                raise TerrainAcquisitionError(
                    "Empty DEM tile response."
                )

            partial.rename(path)

        except httpx.HTTPError as exc:

            raise TerrainAcquisitionError(
                "Copernicus DEM request failed."
            ) from exc

        finally:

            partial.unlink(missing_ok=True)

        return TerrainTile(
            tile_id=tile_id,
            url=url,
            path=path,
            checksum=digest.hexdigest(),
            size_bytes=size,
        )

    def _validate_dataset(
        self,
        dataset,
    ):

        if (
            dataset.driver != "GTiff"
            or dataset.count != 1
            or dataset.crs is None
            or dataset.width != 3600
            or dataset.height != 3600
        ):

            raise TerrainAcquisitionError(
                "Unexpected DEM raster structure."
            )

        horizontal = CRS.from_user_input(
            dataset.crs.to_wkt()
        ).to_2d()

        if not horizontal.equals(
            CRS.from_epsg(4326),
            ignore_axis_order=True,
        ):

            raise TerrainAcquisitionError(
                "Unexpected DEM coordinate reference system."
            )

        if not all(
            math.isclose(
                resolution,
                NATIVE_RESOLUTION_DEGREES,
                rel_tol=1e-7,
                abs_tol=1e-10,
            )
            for resolution in dataset.res
        ):

            raise TerrainAcquisitionError(
                "Unexpected native DEM resolution."
            )

        transform = dataset.transform

        if (
            transform.b != 0
            or transform.d != 0
            or transform.a <= 0
            or transform.e >= 0
        ):

            raise TerrainAcquisitionError(
                "Unexpected DEM grid orientation."
            )

        step = NATIVE_RESOLUTION_DEGREES

        x_index = (
            transform.c + step / 2
        ) / step

        y_index = (
            transform.f - step / 2
        ) / step

        if (
            abs(x_index - round(x_index)) > 1e-5
            or abs(y_index - round(y_index)) > 1e-5
        ):

            raise TerrainAcquisitionError(
                "DEM tile is not aligned to the native grid."
            )

    def fetch_field(
        self,
        geometry,
        staging_directory,
        *,
        coordinate_sharing_confirmed=False,
    ):

        if coordinate_sharing_confirmed is not True:

            raise TerrainAcquisitionError(
                "Field location sharing confirmation required."
            )

        plan = plan_acquisition(
            geometry
        )

        directory = Path(
            staging_directory
        )

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        tiles = [
            self._download_tile(
                identifier,
                directory,
            )
            for identifier in plan["tiles"]
        ]

        with ExitStack() as stack:

            datasets = [
                stack.enter_context(
                    rasterio.open(tile.path)
                )
                for tile in tiles
            ]

            for dataset in datasets:

                self._validate_dataset(dataset)

            mosaic, transform = merge(
                datasets,
                bounds=plan["bounds"],
                res=(
                    NATIVE_RESOLUTION_DEGREES,
                    NATIVE_RESOLUTION_DEGREES,
                ),
                dtype="float32",
                nodata=np.nan,
                masked=True,
            )

            if mosaic.shape[1:] != (
                plan["height"],
                plan["width"],
            ):

                raise TerrainAcquisitionError(
                    "Unexpected terrain mosaic dimensions."
                )

            result = analyze_field(
                mosaic[0],
                transform,
                geometry,
            )

        return {
            "source_code": SOURCE_CODE,
            "dataset_type": "digital_surface_model",
            "horizontal_crs": "EPSG:4326",
            "vertical_reference": "EGM2008",
            "nominal_resolution_m": 30,
            "native_resolution_degrees": (
                NATIVE_RESOLUTION_DEGREES
            ),
            "tiles": tiles,
            "analysis": result,
        }
