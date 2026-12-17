"""
Sentinel-2 Collection 1 acquisition adapter for GeoFarmX.

Retrieves bounded raster windows from Earth Search
and preserves acquisition and processing provenance.
"""

from datetime import date, datetime, timezone
from contextlib import ExitStack
from urllib.parse import urlparse

import httpx
import numpy as np
import rasterio

from rasterio.features import geometry_window
from rasterio.warp import transform_geom
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling

from shapely import contains_xy
from shapely.geometry import shape, box

from app.services.satellite.ndvi_processing import (
    BandEncoding,
    process_ndvi,
)


BASE_URL = "https://earth-search.aws.element84.com/v1"

COLLECTION = "sentinel-2-c1-l2a"

SOURCE_CODE = "sentinel2_l2a"

REQUIRED_ASSETS = (
    "red",
    "nir",
    "scl",
)

MAX_SEARCH_DAYS = 90

MAX_SEARCH_RESULTS = 50

MAX_WINDOW_PIXELS = 250_000

ASSET_BUCKET = "e84-earth-search-sentinel-data"

ADAPTER_VERSION = "sentinel2_collection1_v1"


class Sentinel2Error(RuntimeError):

    pass


def require(condition, message):

    if not condition:

        raise Sentinel2Error(message)


def validate_geometry(geometry):

    try:

        field = shape(geometry)

    except Exception as error:

        raise Sentinel2Error(
            "Invalid field geometry."
        ) from error

    require(
        field.geom_type in (
            "Polygon",
            "MultiPolygon",
        ),
        "Field geometry must be a polygon or multipolygon.",
    )

    require(
        field.is_valid
        and not field.is_empty
        and not field.has_z,
        "Invalid or unsupported field geometry.",
    )

    west, south, east, north = field.bounds

    require(
        -180 <= west < east <= 180
        and -90 <= south < north <= 90,
        "Field coordinates are outside WGS84 bounds.",
    )

    require(
        east - west < 180,
        "Antimeridian-spanning fields are unsupported.",
    )

    return field


def validate_date_range(start_date, end_date):

    try:

        start = date.fromisoformat(start_date)

        end = date.fromisoformat(end_date)

    except (ValueError, TypeError) as error:

        raise Sentinel2Error(
            "Dates must use YYYY-MM-DD format."
        ) from error

    require(
        start <= end,
        "Start date must not be after end date.",
    )

    require(
        (end - start).days + 1 <= MAX_SEARCH_DAYS,
        "Satellite search exceeds the 90-day limit.",
    )

    require(
        end <= datetime.now(timezone.utc).date(),
        "Future satellite dates are not supported.",
    )

    return (
        f"{start.isoformat()}T00:00:00Z/"
        f"{end.isoformat()}T23:59:59.999999Z"
    )


def get_acquisition_time(item):

    value = item.get(
        "properties",
        {},
    ).get("datetime")

    try:

        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except (TypeError, ValueError, AttributeError) as error:

        raise Sentinel2Error(
            "Invalid satellite acquisition time."
        ) from error

    require(
        timestamp.tzinfo is not None,
        "Satellite acquisition time requires timezone.",
    )

    return timestamp.astimezone(timezone.utc)


def trusted_asset_url(href):

    require(
        isinstance(href, str),
        "Missing raster asset URL.",
    )

    parsed = urlparse(href)

    if parsed.scheme == "s3":

        require(
            parsed.netloc == ASSET_BUCKET,
            "Untrusted Sentinel-2 storage bucket.",
        )

        href = (
            f"https://{ASSET_BUCKET}"
            ".s3.us-west-2.amazonaws.com"
            + parsed.path
        )

        parsed = urlparse(href)

    allowed_hosts = {
        f"{ASSET_BUCKET}.s3.amazonaws.com",
        f"{ASSET_BUCKET}.s3.us-west-2.amazonaws.com",
    }

    require(
        parsed.scheme == "https"
        and parsed.hostname in allowed_hosts
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment,
        "Untrusted Sentinel-2 raster URL.",
    )

    try:

        require(
            parsed.port in (None, 443),
            "Unsupported raster URL port.",
        )

    except ValueError as error:

        raise Sentinel2Error(
            "Invalid raster URL port."
        ) from error

    require(
        parsed.path.lower().endswith(".tif"),
        "Expected a GeoTIFF raster asset.",
    )

    return href


def get_encoding(asset):

    try:

        metadata = asset["raster:bands"][0]

        return BandEncoding(
            scale=float(metadata["scale"]),
            offset=float(metadata["offset"]),
            nodata=float(metadata["nodata"]),
        )

    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as error:

        raise Sentinel2Error(
            "Missing or invalid reflectance encoding."
        ) from error


def validate_item(item, field):

    require(
        item.get("collection") == COLLECTION,
        "Unsupported Sentinel-2 collection.",
    )

    require(
        isinstance(item.get("id"), str)
        and bool(item["id"]),
        "Missing satellite scene identifier.",
    )

    get_acquisition_time(item)

    assets = item.get("assets", {})

    for key in REQUIRED_ASSETS:

        require(
            key in assets,
            f"Missing required raster asset: {key}",
        )

        trusted_asset_url(
            assets[key].get("href")
        )

    get_encoding(assets["red"])

    get_encoding(assets["nir"])

    try:

        footprint = shape(item["geometry"])

    except Exception as error:

        raise Sentinel2Error(
            "Invalid satellite footprint."
        ) from error

    if (
        not footprint.is_valid
        or footprint.is_empty
        or not footprint.covers(field)
    ):

        raise Sentinel2Error(
            "Satellite scene does not cover the complete field."
        )


def verify_encoding(dataset, encoding):

    scale = dataset.scales[0]

    offset = dataset.offsets[0]

    require(
        np.isclose(scale, 1.0)
        or np.isclose(scale, encoding.scale),
        "Embedded raster scale conflicts with STAC metadata.",
    )

    require(
        np.isclose(offset, 0.0)
        or np.isclose(offset, encoding.offset),
        "Embedded raster offset conflicts with STAC metadata.",
    )

    if dataset.nodata is not None:

        require(
            dataset.nodata == encoding.nodata,
            "Raster no-data value conflicts with STAC metadata.",
        )


def raster_window(dataset, geometry, padding=0):

    projected = transform_geom(
        "EPSG:4326",
        dataset.crs,
        geometry,
    )

    field = shape(projected)

    require(
        field.is_valid and not field.is_empty,
        "Projected field geometry is invalid.",
    )

    require(
        box(*dataset.bounds).covers(field),
        "Raster does not cover the complete field.",
    )

    window = geometry_window(
        dataset,
        [projected],
        pad_x=padding,
        pad_y=padding,
    )

    rows = int(window.height)

    columns = int(window.width)

    require(
        rows > 0 and columns > 0,
        "Empty raster window.",
    )

    require(
        rows * columns <= MAX_WINDOW_PIXELS,
        "Raster window exceeds the processing limit.",
    )

    return field, window


def extract_window(dataset, window):

    return {
        "data": dataset.read(
            1,
            window=window,
            masked=True,
        ),
        "transform": dataset.window_transform(window),
        "crs": dataset.crs,
        "window": {
            "column_offset": int(window.col_off),
            "row_offset": int(window.row_off),
            "width": int(window.width),
            "height": int(window.height),
        },
    }


def cloud_score(item):

    value = item["properties"].get(
        "eo:cloud_cover"
    )

    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and np.isfinite(value)
        and 0 <= value <= 100
    ):

        return float(value)

    return 101.0


class Sentinel2Adapter:

    def __init__(self, client: httpx.Client):

        self.client = client


    # ================================================
    # SATELLITE SCENE DISCOVERY
    # ================================================

    def discover(
        self,
        geometry,
        start_date,
        end_date,
        *,
        coordinate_sharing_confirmed=False,
    ):

        require(
            coordinate_sharing_confirmed is True,
            "Coordinate sharing confirmation is required.",
        )

        field = validate_geometry(geometry)

        datetime_range = validate_date_range(
            start_date,
            end_date,
        )

        try:

            response = self.client.post(
                f"{BASE_URL}/search",
                json={
                    "collections": [COLLECTION],
                    "intersects": geometry,
                    "datetime": datetime_range,
                    "limit": MAX_SEARCH_RESULTS,
                },
            )

            response.raise_for_status()

            payload = response.json()

        except (
            httpx.HTTPError,
            ValueError,
        ) as error:

            raise Sentinel2Error(
                "Sentinel-2 scene search failed."
            ) from error

        require(
            isinstance(payload, dict),
            "Invalid STAC search response.",
        )

        items = payload.get("features")

        require(
            isinstance(items, list),
            "Invalid STAC search response.",
        )

        eligible = []

        rejected = []

        seen = set()

        for item in items:

            if not isinstance(item, dict):

                rejected.append({
                    "scene_id": None,
                    "reason": "Invalid STAC item.",
                })

                continue

            try:

                validate_item(item, field)

                acquired = get_acquisition_time(item)

                require(
                    start_date
                    <= acquired.date().isoformat()
                    <= end_date,
                    "Scene lies outside the requested date range.",
                )

            except Sentinel2Error as error:

                rejected.append({
                    "scene_id": item.get("id"),
                    "reason": str(error),
                })

                continue

            if item["id"] in seen:

                continue

            seen.add(item["id"])

            eligible.append(item)

        eligible.sort(
            key=lambda item: (
                cloud_score(item),
                -get_acquisition_time(item).timestamp(),
                item["id"],
            )
        )

        truncated = any(
            isinstance(link, dict)
            and link.get("rel") == "next"
            for link in payload.get("links", [])
        )

        return {
            "scenes": eligible,
            "rejected": rejected,
            "returned_scene_count": len(items),
            "search_truncated": truncated,
            "selection_method": (
                "lowest_scene_cloud_cover_then_latest"
                "_within_returned_batch"
            ),
        }


    # ================================================
    # FIELD-LEVEL SATELLITE ACQUISITION
    # ================================================

    def fetch_field(
        self,
        geometry,
        start_date,
        end_date,
        *,
        coordinate_sharing_confirmed=False,
    ):

        search = self.discover(
            geometry,
            start_date,
            end_date,
            coordinate_sharing_confirmed=(
                coordinate_sharing_confirmed
            ),
        )

        require(
            bool(search["scenes"]),
            "No eligible Sentinel-2 scene covers the field.",
        )

        item = search["scenes"][0]

        assets = item["assets"]

        red_encoding = get_encoding(
            assets["red"]
        )

        nir_encoding = get_encoding(
            assets["nir"]
        )

        try:

            with rasterio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                GDAL_HTTP_TIMEOUT="60",
                GDAL_HTTP_MAX_RETRY="1",
            ):

                with ExitStack() as stack:

                    red = stack.enter_context(
                        rasterio.open(
                            trusted_asset_url(
                                assets["red"]["href"]
                            )
                        )
                    )

                    nir = stack.enter_context(
                        rasterio.open(
                            trusted_asset_url(
                                assets["nir"]["href"]
                            )
                        )
                    )

                    scl = stack.enter_context(
                        rasterio.open(
                            trusted_asset_url(
                                assets["scl"]["href"]
                            )
                        )
                    )

                    require(
                        red.crs is not None
                        and nir.crs is not None
                        and scl.crs is not None
                        and red.crs.is_projected,
                        "Missing or unsupported raster CRS.",
                    )

                    require(
                        red.count == 1
                        and nir.count == 1
                        and scl.count == 1,
                        "Expected single-band satellite rasters.",
                    )

                    require(
                        red.crs == nir.crs
                        and red.shape == nir.shape
                        and red.transform.almost_equals(
                            nir.transform
                        ),
                        "Red and NIR native grids do not match.",
                    )

                    require(
                        np.allclose(red.res, (10, 10))
                        and np.allclose(nir.res, (10, 10))
                        and np.allclose(scl.res, (20, 20)),
                        "Unexpected satellite raster resolution.",
                    )

                    verify_encoding(red, red_encoding)

                    verify_encoding(nir, nir_encoding)

                    field, window = raster_window(
                        red,
                        geometry,
                    )

                    red_window = extract_window(
                        red,
                        window,
                    )

                    nir_window = extract_window(
                        nir,
                        window,
                    )

                    _, scl_window = raster_window(
                        scl,
                        geometry,
                        padding=1,
                    )

                    scl_native = extract_window(
                        scl,
                        scl_window,
                    )

                    transform = red_window["transform"]

                    rows, columns = (
                        red_window["data"].shape
                    )

                    require(
                        np.isclose(transform.b, 0)
                        and np.isclose(transform.d, 0)
                        and transform.a > 0
                        and transform.e < 0,
                        "Unsupported native raster orientation.",
                    )

                    x = (
                        transform.c
                        + (
                            np.arange(columns) + 0.5
                        ) * transform.a
                    )

                    y = (
                        transform.f
                        + (
                            np.arange(rows) + 0.5
                        ) * transform.e
                    )

                    field_mask = contains_xy(
                        field,
                        x[None, :],
                        y[:, None],
                    )

                    with WarpedVRT(
                        scl,
                        crs=red.crs,
                        transform=transform,
                        width=columns,
                        height=rows,
                        src_nodata=0,
                        nodata=0,
                        resampling=Resampling.nearest,
                    ) as vrt:

                        aligned_scl = vrt.read(1)

                    result = process_ndvi(
                        red_window["data"],
                        nir_window["data"],
                        aligned_scl,
                        field_mask,
                        red_encoding=red_encoding,
                        nir_encoding=nir_encoding,
                    )

                    output_crs = red.crs

        except Sentinel2Error:

            raise

        except (
            rasterio.errors.RasterioError,
            ValueError,
            OSError,
        ) as error:

            raise Sentinel2Error(
                "Satellite raster processing failed."
            ) from error

        acquired = get_acquisition_time(item)

        analysis = result.analysis

        analysis.update({
            "source_code": SOURCE_CODE,
            "collection": COLLECTION,
            "scene_id": item["id"],
            "acquisition_time": acquired.isoformat(),
            "scene_cloud_cover": (
                item["properties"].get(
                    "eo:cloud_cover"
                )
            ),
            "spatial_resolution_m": 10,
            "classification_resolution_m": 20,
            "scl_resampling": "nearest",
            "pixel_selection": "strict_interior_center",
            "adapter_version": ADAPTER_VERSION,
            "search_truncated": search["search_truncated"],
        })

        return {
            "analysis": analysis,
            "ndvi": result.ndvi,
            "crs": output_crs,
            "transform": transform,
            "field_mask": field_mask,
            "aligned_scl": aligned_scl,
            "scene": item,
            "source_windows": {
                "red": red_window,
                "nir": nir_window,
                "scl": scl_native,
            },
            "provenance": {
                "provider": "Copernicus / ESA",
                "access_provider": "Element 84",
                "endpoint": BASE_URL,
                "collection": COLLECTION,
                "scene_id": item["id"],
                "acquisition_time": acquired.isoformat(),
                "attribution": (
                    "Contains modified Copernicus "
                    f"Sentinel data {acquired.year}"
                ),
                "selection_method": (
                    search["selection_method"]
                ),
                "returned_scene_count": (
                    search["returned_scene_count"]
                ),
                "eligible_scene_count": (
                    len(search["scenes"])
                ),
                "search_truncated": (
                    search["search_truncated"]
                ),
                "source_support": (
                    "native_raster_windows"
                ),
                "full_original_asset_downloaded": False,
            },
        }
