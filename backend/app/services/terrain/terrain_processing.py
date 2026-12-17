"""
GeoFarmX terrain analytics.

Processes geographic DEM rasters using metric geodesic
distances while preserving native elevation values.
"""

import math

import numpy as np

from pyproj import Geod

from shapely import contains_xy, prepare
from shapely.geometry import shape
from shapely import transform as transform_geometry


PROCESSING_VERSION = "terrain_metrics_v2"

FLAT_SLOPE_THRESHOLD_DEGREES = 0.1

ASPECT_CONCENTRATION_THRESHOLD = 0.1

GEOD = Geod(ellps="WGS84")


def summarize_values(values):

    values = np.asarray(
        values,
        dtype=np.float64,
    )

    values = values[
        np.isfinite(values)
    ]

    if values.size == 0:

        return {
            "count": 0,
            "minimum": None,
            "maximum": None,
            "mean": None,
            "median": None,
            "standard_deviation": None,
            "range": None,
        }

    return {
        "count": int(values.size),
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "standard_deviation": float(values.std()),
        "range": float(values.max() - values.min()),
    }


def circular_aspect_summary(aspects):

    values = np.asarray(
        aspects,
        dtype=np.float64,
    )

    values = values[
        np.isfinite(values)
    ]

    if values.size == 0:

        return {
            "count": 0,
            "mean_direction": None,
            "resultant_length": None,
        }

    radians = np.radians(values)

    sine = float(np.sin(radians).mean())

    cosine = float(np.cos(radians).mean())

    concentration = min(
        1.0,
        math.hypot(sine, cosine),
    )

    direction = (
        math.degrees(
            math.atan2(sine, cosine)
        ) % 360
    )

    if math.isclose(direction, 360.0):
        direction = 0.0

    return {
        "count": int(values.size),
        "mean_direction": (
            direction
            if concentration >= ASPECT_CONCENTRATION_THRESHOLD
            else None
        ),
        "resultant_length": concentration,
    }


def calculate_derivatives(
    elevation,
    transform,
):

    masked = np.ma.asarray(
        elevation,
        dtype=np.float64,
    )

    data = masked.filled(np.nan)

    if data.ndim != 2:

        raise ValueError(
            "Elevation must be a two-dimensional raster."
        )

    if not (
        transform.a > 0
        and transform.e < 0
        and transform.b == 0
        and transform.d == 0
    ):

        raise ValueError(
            "Expected north-up geographic raster."
        )

    rows, columns = data.shape

    slope = np.full(
        data.shape,
        np.nan,
    )

    aspect = np.full(
        data.shape,
        np.nan,
    )

    if rows < 3 or columns < 3:

        return slope, aspect

    x_step = transform.a

    y_step = abs(transform.e)

    longitudes = (
        transform.c
        + np.arange(columns) * x_step
        + x_step / 2
    )

    latitudes = (
        transform.f
        - np.arange(rows) * y_step
        - y_step / 2
    )

    interior_latitudes = latitudes[1:-1]

    reference_longitude = float(
        longitudes[columns // 2]
    )

    if (
        np.any(latitudes >= 90)
        or np.any(latitudes <= -90)
    ):

        raise ValueError(
            "Raster latitude exceeds supported range."
        )

    longitude_vector = np.full(
        interior_latitudes.shape,
        reference_longitude,
    )

    _, _, dx = GEOD.inv(
        longitude_vector - x_step,
        interior_latitudes,
        longitude_vector + x_step,
        interior_latitudes,
    )

    _, _, dy = GEOD.inv(
        longitude_vector,
        interior_latitudes - y_step,
        longitude_vector,
        interior_latitudes + y_step,
    )

    if (
        np.any(~np.isfinite(dx))
        or np.any(~np.isfinite(dy))
        or np.any(dx <= 0)
        or np.any(dy <= 0)
    ):

        raise ValueError(
            "Invalid metric pixel distances."
        )

    center = data[1:-1, 1:-1]

    east = data[1:-1, 2:]

    west = data[1:-1, :-2]

    north = data[:-2, 1:-1]

    south = data[2:, 1:-1]

    valid = (
        np.isfinite(center)
        & np.isfinite(east)
        & np.isfinite(west)
        & np.isfinite(north)
        & np.isfinite(south)
    )

    dzdx = (
        east - west
    ) / dx[:, None]

    dzdy = (
        north - south
    ) / dy[:, None]

    slope_inner = np.degrees(
        np.arctan(
            np.hypot(dzdx, dzdy)
        )
    )

    aspect_inner = (
        np.degrees(
            np.arctan2(
                -dzdx,
                -dzdy,
            )
        ) + 360
    ) % 360

    slope[1:-1, 1:-1] = np.where(
        valid,
        slope_inner,
        np.nan,
    )

    aspect_valid = (
        valid
        & (
            slope_inner
            >= FLAT_SLOPE_THRESHOLD_DEGREES
        )
    )

    aspect[1:-1, 1:-1] = np.where(
        aspect_valid,
        aspect_inner,
        np.nan,
    )

    return slope, aspect



def strict_pixel_center_mask(
    geometry,
    raster_shape,
    transform,
):
    """
    Select only pixel centers strictly inside the field.

    Geometry and pixel centers are represented in a common
    grid coordinate system to remove tiny floating-point
    differences between aligned raster windows.
    """

    if not (
        transform.a > 0
        and transform.e < 0
        and transform.b == 0
        and transform.d == 0
    ):

        raise ValueError(
            "Expected north-up geographic DEM grid."
        )

    field = shape(geometry)

    if (
        field.geom_type not in {
            "Polygon", "MultiPolygon"
        }
        or field.is_empty
        or not field.is_valid
    ):

        raise ValueError(
            "Invalid polygonal field geometry."
        )

    rows, columns = raster_shape

    x_step = transform.a

    y_step = abs(transform.e)

    precision = 8

    def to_grid(x, y, z=None):

        return (
            np.round(
                np.asarray(x) / x_step,
                precision,
            ),
            np.round(
                np.asarray(y) / y_step,
                precision,
            ),
        )

    def to_grid_coordinates(coordinates):

        return np.column_stack(
            to_grid(
                coordinates[:, 0],
                coordinates[:, 1],
            )
        )

    grid_field = transform_geometry(
        field,
        to_grid_coordinates,
        include_z=False,
    )

    if (
        grid_field.is_empty
        or not grid_field.is_valid
    ):

        raise ValueError(
            "Field geometry invalid after grid conversion."
        )

    prepare(grid_field)

    first_column = round(
        transform.c / x_step + 0.5,
        precision,
    )

    first_row = round(
        transform.f / y_step - 0.5,
        precision,
    )

    x_centers = (
        first_column
        + np.arange(columns, dtype=np.float64)
    )

    y_centers = (
        first_row
        - np.arange(rows, dtype=np.float64)
    )

    return contains_xy(
        grid_field,
        x_centers[None, :],
        y_centers[:, None],
    )


def analyze_field(
    elevation,
    transform,
    geometry,
):

    masked = np.ma.asarray(
        elevation,
        dtype=np.float64,
    )

    data = masked.filled(np.nan)

    selected = strict_pixel_center_mask(
        geometry,
        data.shape,
        transform,
    )

    selected_count = int(
        np.count_nonzero(selected)
    )

    elevation_valid = (
        selected
        & np.isfinite(data)
    )

    slope, aspect = calculate_derivatives(
        masked,
        transform,
    )

    slope_valid = (
        selected
        & np.isfinite(slope)
    )

    aspect_valid = (
        selected
        & np.isfinite(aspect)
    )

    elevation_summary = summarize_values(
        data[elevation_valid]
    )

    slope_summary = summarize_values(
        slope[slope_valid]
    )

    aspect_summary = circular_aspect_summary(
        aspect[aspect_valid]
    )

    quality_flags = [
        "digital_surface_model",
        "not_certified_topographic_survey",
        "strict_interior_pixel_center_statistics",
        "grid_coordinate_precision_8_decimals",
        "historical_elevation_source",
    ]

    if selected_count == 0:

        quality_flags.append(
            "field_has_no_selected_dem_pixel_centers"
        )

    elif elevation_summary["count"] < selected_count:

        quality_flags.append(
            "incomplete_elevation_coverage"
        )

    if slope_summary["count"] < elevation_summary["count"]:

        quality_flags.append(
            "incomplete_slope_neighborhood"
        )

    if (
        slope_summary["count"] > 0
        and aspect_summary["count"] == 0
    ):

        quality_flags.append(
            "aspect_unavailable_flat_or_invalid_terrain"
        )

    if (
        aspect_summary["count"] > 0
        and aspect_summary["mean_direction"] is None
    ):

        quality_flags.append(
            "no_concentrated_mean_aspect"
        )

    return {
        "processing_version": PROCESSING_VERSION,
        "selected_pixel_count": selected_count,
        "elevation": elevation_summary,
        "slope_degrees": slope_summary,
        "aspect_degrees": aspect_summary,
        "valid_elevation_fraction": (
            elevation_summary["count"] / selected_count
            if selected_count
            else None
        ),
        "valid_slope_fraction": (
            slope_summary["count"] / selected_count
            if selected_count
            else None
        ),
        "valid_aspect_fraction": (
            aspect_summary["count"] / selected_count
            if selected_count
            else None
        ),
        "quality_flags": sorted(
            set(quality_flags)
        ),
    }
