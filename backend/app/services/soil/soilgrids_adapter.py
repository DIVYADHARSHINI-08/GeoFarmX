"""
GeoFarmX SoilGrids WCS acquisition adapter.

Preserves original raster payloads, normalized estimates,
prediction quantiles, and spatial provenance.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from typing import Literal
import math
import time

import httpx
import numpy as np

from pyproj import CRS, Transformer

from rasterio.io import MemoryFile


WCS_ENDPOINT = "https://maps.isric.org/mapserv"

WCS_CRS = (
    "http://www.opengis.net/def/crs/EPSG/0/152160"
)

NATIVE_CRS = CRS.from_proj4(
    "+proj=igh +datum=WGS84 +units=m +no_defs"
)

DEPTH_INTERVALS = {
    "0-5cm": (0, 5),
    "5-15cm": (5, 15),
    "15-30cm": (15, 30),
    "30-60cm": (30, 60),
    "60-100cm": (60, 100),
    "100-200cm": (100, 200),
}

TEXTURE_PROPERTIES = {
    "sand",
    "silt",
    "clay",
}

MAX_RASTER_BYTES = 10_000_000

MAX_RASTER_PIXELS = 4096

TEXTURE_TOLERANCE = 1.0

PROCESSING_VERSION = "soilgrids_wcs_v2"


class SoilGridsError(RuntimeError):

    """Raised when SoilGrids acquisition cannot be validated."""


@dataclass(frozen=True)
class SoilPropertyDefinition:

    code: str
    display_name: str
    native_unit: str
    canonical_unit: str
    conversion_factor: float
    minimum: float
    maximum: float
    primary_statistic: str


SOIL_PROPERTIES = {
    "phh2o": SoilPropertyDefinition(
        "phh2o",
        "Soil pH in water",
        "pH x 10",
        "pH",
        10,
        0,
        14,
        "Q0.5",
    ),
    "soc": SoilPropertyDefinition(
        "soc",
        "Soil organic carbon",
        "dg/kg",
        "g/kg",
        10,
        0,
        1000,
        "Q0.5",
    ),
    "nitrogen": SoilPropertyDefinition(
        "nitrogen",
        "Total soil nitrogen",
        "cg/kg",
        "g/kg",
        100,
        0,
        1000,
        "Q0.5",
    ),
    "sand": SoilPropertyDefinition(
        "sand",
        "Sand content",
        "g/kg",
        "%",
        10,
        0,
        100,
        "mean",
    ),
    "silt": SoilPropertyDefinition(
        "silt",
        "Silt content",
        "g/kg",
        "%",
        10,
        0,
        100,
        "mean",
    ),
    "clay": SoilPropertyDefinition(
        "clay",
        "Clay content",
        "g/kg",
        "%",
        10,
        0,
        100,
        "mean",
    ),
}


@dataclass(frozen=True)
class SoilRasterSample:

    property_code: str
    coverage_id: str

    depth: str
    statistic: str

    native_value: float | None
    normalized_value: float | None

    native_unit: str
    canonical_unit: str

    value_status: Literal[
        "present",
        "missing",
        "invalid",
    ]

    missing_reason: str | None

    checksum: str
    payload: bytes

    raster_width: int
    raster_height: int

    resolution_m: float

    raster_crs_wkt: str
    affine_transform: tuple[float, ...]

    sample_row: int
    sample_column: int

    sampled_at: datetime


@dataclass(frozen=True)
class SoilPropertyEstimate:

    code: str
    depth: str

    primary_statistic: str

    primary_value: float | None

    median: float | None
    mean: float | None

    lower_quantile: float | None
    upper_quantile: float | None

    unit: str

    quality_flags: tuple[str, ...]


@dataclass(frozen=True)
class SoilAcquisitionBatch:

    latitude: float
    longitude: float

    depth: str

    acquired_at: datetime

    estimates: tuple[SoilPropertyEstimate, ...]

    rasters: tuple[SoilRasterSample, ...]

    texture_total: float | None

    texture_composition_valid: bool

    spatial_support: str = "grid_cell"

    evidence_type: str = "model_prediction"

    temporal_kind: str = "static"


def normalize_value(
    code: str,
    raw_value: float,
) -> float:

    definition = SOIL_PROPERTIES[code]

    if not math.isfinite(raw_value):

        raise ValueError(
            "Nonfinite soil value."
        )

    normalized = (
        raw_value / definition.conversion_factor
    )

    if not (
        definition.minimum
        <= normalized
        <= definition.maximum
    ):

        raise ValueError(
            "Soil value outside supported physical range."
        )

    return normalized


def assess_texture(
    sand: float | None,
    silt: float | None,
    clay: float | None,
) -> tuple[float | None, bool]:

    values = (sand, silt, clay)

    if any(
        value is None
        or not math.isfinite(value)
        or not 0 <= value <= 100
        for value in values
    ):

        return None, False

    total = math.fsum(
        value
        for value in values
        if value is not None
    )

    return (
        total,
        abs(total - 100) <= TEXTURE_TOLERANCE + 1e-9,
    )


def validate_coordinates(
    latitude: float,
    longitude: float,
) -> None:

    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90 < latitude < 90
        and -180 <= longitude <= 180
    ):

        raise SoilGridsError(
            "Invalid SoilGrids coordinates."
        )


def create_bounds(
    latitude: float,
    longitude: float,
) -> tuple[float, float, float, float]:

    validate_coordinates(
        latitude,
        longitude,
    )

    transformer = Transformer.from_crs(
        "EPSG:4326",
        NATIVE_CRS,
        always_xy=True,
    )

    x, y = transformer.transform(
        longitude,
        latitude,
    )

    if not (
        math.isfinite(x)
        and math.isfinite(y)
    ):

        raise SoilGridsError(
            "Unable to transform coordinates."
        )

    west = math.floor(
        (x - 1000) / 250
    ) * 250

    south = math.floor(
        (y - 1000) / 250
    ) * 250

    return (
        west,
        south,
        west + 2000,
        south + 2000,
    )



def apply_coverage_quality_policy(
    batch: SoilAcquisitionBatch,
) -> SoilAcquisitionBatch:
    """
    Withhold suspicious all-zero soil predictions.

    Individual zero-valued soil properties remain valid.
    Original raster bytes and native sample values are preserved.
    """

    expected = {
        (code, statistic)
        for code in SOIL_PROPERTIES
        for statistic in (
            ("Q0.05", "Q0.5", "Q0.95", "mean")
            if code in TEXTURE_PROPERTIES
            else ("Q0.05", "Q0.5", "Q0.95")
        )
    }

    actual = {
        (sample.property_code, sample.statistic)
        for sample in batch.rasters
    }

    if (
        len(batch.rasters) != len(expected)
        or actual != expected
    ):
        return batch

    suspected_no_coverage = all(
        sample.native_value == 0
        and sample.normalized_value == 0
        and sample.value_status == "present"
        for sample in batch.rasters
    )

    if not suspected_no_coverage:

        return batch

    reason = (
        "All sampled SoilGrids predictions are zero. "
        "Suspected unavailable soil coverage."
    )

    rasters = tuple(
        replace(
            sample,
            normalized_value=None,
            value_status="missing",
            missing_reason=reason,
        )
        for sample in batch.rasters
    )

    estimates = tuple(
        replace(
            estimate,
            primary_value=None,
            median=None,
            mean=None,
            lower_quantile=None,
            upper_quantile=None,
            quality_flags=tuple(
                sorted(
                    set(estimate.quality_flags)
                    | {
                        "suspected_unmarked_no_coverage",
                        "primary_value_unavailable",
                        "prediction_interval_incomplete",
                    }
                )
            ),
        )
        for estimate in batch.estimates
    )

    return replace(
        batch,
        rasters=rasters,
        estimates=estimates,
        texture_total=None,
        texture_composition_valid=False,
    )


class SoilGridsAdapter:

    def __init__(
        self,
        client: httpx.Client,
        *,
        request_delay_seconds: float = 1.0,
    ) -> None:

        if not (
            math.isfinite(request_delay_seconds)
            and request_delay_seconds >= 0
        ):

            raise ValueError(
                "Invalid request delay."
            )

        self.client = client

        self.request_delay_seconds = (
            request_delay_seconds
        )


    def _download(
        self,
        property_code: str,
        coverage_id: str,
        bounds: tuple[float, float, float, float],
    ) -> bytes:

        west, south, east, north = bounds

        params = [
            ("map", f"/map/{property_code}.map"),
            ("SERVICE", "WCS"),
            ("VERSION", "2.0.1"),
            ("REQUEST", "GetCoverage"),
            ("COVERAGEID", coverage_id),
            ("FORMAT", "GEOTIFF_INT16"),
            ("SUBSET", f"X({west},{east})"),
            ("SUBSET", f"Y({south},{north})"),
            ("SUBSETTINGCRS", WCS_CRS),
            ("OUTPUTCRS", WCS_CRS),
        ]

        try:

            with self.client.stream(
                "GET",
                WCS_ENDPOINT,
                params=params,
            ) as response:

                response.raise_for_status()

                chunks = []

                size = 0

                for chunk in response.iter_bytes():

                    size += len(chunk)

                    if size > MAX_RASTER_BYTES:

                        raise SoilGridsError(
                            "Soil raster exceeds download limit."
                        )

                    chunks.append(chunk)

        except httpx.HTTPError:

            raise SoilGridsError(
                "SoilGrids WCS request failed."
            ) from None

        payload = b"".join(chunks)

        if not payload.startswith(
            (b"II*\x00", b"MM\x00*")
        ):

            raise SoilGridsError(
                "SoilGrids returned an invalid GeoTIFF."
            )

        return payload


    def _sample_raster(
        self,
        *,
        property_code: str,
        depth: str,
        statistic: str,
        latitude: float,
        longitude: float,
        payload: bytes,
    ) -> SoilRasterSample:

        definition = SOIL_PROPERTIES[
            property_code
        ]

        coverage_id = (
            f"{property_code}_{depth}_{statistic}"
        )

        with MemoryFile(payload) as memory:

            with memory.open() as raster:

                if (
                    raster.count != 1
                    or raster.crs is None
                    or raster.width <= 0
                    or raster.height <= 0
                    or raster.width * raster.height
                    > MAX_RASTER_PIXELS
                ):

                    raise SoilGridsError(
                        "Invalid soil raster structure."
                    )

                if not (
                    249 <= raster.res[0] <= 251
                    and 249 <= raster.res[1] <= 251
                ):

                    raise SoilGridsError(
                        "Unexpected SoilGrids resolution."
                    )

                actual_crs = CRS.from_user_input(
                    raster.crs.to_wkt()
                )

                if not actual_crs.is_projected:

                    raise SoilGridsError(
                        "Expected a projected soil raster."
                    )

                if any(
                    abs(axis.unit_conversion_factor - 1)
                    > 1e-8
                    for axis in actual_crs.axis_info[:2]
                ):

                    raise SoilGridsError(
                        "Expected metre-based raster axes."
                    )

                transformer = Transformer.from_crs(
                    "EPSG:4326",
                    actual_crs,
                    always_xy=True,
                )

                sample_x, sample_y = (
                    transformer.transform(
                        longitude,
                        latitude,
                    )
                )

                native_transformer = Transformer.from_crs(
                    "EPSG:4326",
                    NATIVE_CRS,
                    always_xy=True,
                )

                native_x, native_y = (
                    native_transformer.transform(
                        longitude,
                        latitude,
                    )
                )

                if not all(
                    math.isfinite(value)
                    for value in (
                        sample_x,
                        sample_y,
                        native_x,
                        native_y,
                    )
                ):

                    raise SoilGridsError(
                        "Invalid raster coordinate transformation."
                    )

                if math.hypot(
                    sample_x - native_x,
                    sample_y - native_y,
                ) > 1:

                    raise SoilGridsError(
                        "Unexpected SoilGrids projection."
                    )

                row, column = raster.index(
                    sample_x,
                    sample_y,
                )

                if not (
                    0 <= row < raster.height
                    and 0 <= column < raster.width
                ):

                    raise SoilGridsError(
                        "Requested point is outside raster."
                    )

                array = raster.read(
                    1,
                    masked=True,
                )

                pixel = array[
                    row,
                    column,
                ]

                native_value = None

                normalized_value = None

                status = "missing"

                reason = "Raster NoData pixel."

                if not np.ma.is_masked(pixel):

                    candidate = float(pixel)

                    if math.isfinite(candidate):

                        native_value = candidate

                    try:

                        normalized_value = normalize_value(
                            property_code,
                            candidate,
                        )

                        status = "present"

                        reason = None

                    except ValueError:

                        status = "invalid"

                        reason = (
                            "Nonfinite or out-of-range soil value."
                        )

                return SoilRasterSample(
                    property_code=property_code,
                    coverage_id=coverage_id,
                    depth=depth,
                    statistic=statistic,
                    native_value=native_value,
                    normalized_value=normalized_value,
                    native_unit=definition.native_unit,
                    canonical_unit=definition.canonical_unit,
                    value_status=status,
                    missing_reason=reason,
                    checksum=sha256(payload).hexdigest(),
                    payload=payload,
                    raster_width=raster.width,
                    raster_height=raster.height,
                    resolution_m=float(raster.res[0]),
                    raster_crs_wkt=raster.crs.to_wkt(),
                    affine_transform=tuple(
                        raster.transform
                    ),
                    sample_row=row,
                    sample_column=column,
                    sampled_at=datetime.now(timezone.utc),
                )


    def fetch_depth(
        self,
        *,
        latitude: float,
        longitude: float,
        depth: str,
        coordinate_sharing_confirmed: bool = False,
    ) -> SoilAcquisitionBatch:

        if coordinate_sharing_confirmed is not True:

            raise SoilGridsError(
                "Coordinate sharing confirmation required."
            )

        if depth not in DEPTH_INTERVALS:

            raise SoilGridsError(
                "Unsupported soil depth interval."
            )

        bounds = create_bounds(
            latitude,
            longitude,
        )

        rasters = []

        estimates = []

        reference_grid = None

        for code, definition in SOIL_PROPERTIES.items():

            statistics = [
                "Q0.05",
                "Q0.5",
                "Q0.95",
            ]

            if code in TEXTURE_PROPERTIES:

                statistics.append("mean")

            samples = {}

            for statistic in statistics:

                coverage_id = (
                    f"{code}_{depth}_{statistic}"
                )

                payload = self._download(
                    code,
                    coverage_id,
                    bounds,
                )

                sample = self._sample_raster(
                    property_code=code,
                    depth=depth,
                    statistic=statistic,
                    latitude=latitude,
                    longitude=longitude,
                    payload=payload,
                )

                grid = (
                    sample.raster_crs_wkt,
                    sample.affine_transform,
                    sample.raster_width,
                    sample.raster_height,
                    sample.sample_row,
                    sample.sample_column,
                )

                if reference_grid is None:

                    reference_grid = grid

                elif grid != reference_grid:

                    raise SoilGridsError(
                        "Soil raster alignment mismatch."
                    )

                samples[statistic] = sample

                rasters.append(sample)

                if self.request_delay_seconds:

                    time.sleep(
                        self.request_delay_seconds
                    )

            primary = samples[
                definition.primary_statistic
            ]

            median = samples[
                "Q0.5"
            ].normalized_value

            lower = samples[
                "Q0.05"
            ].normalized_value

            upper = samples[
                "Q0.95"
            ].normalized_value

            mean_sample = samples.get(
                "mean"
            )

            mean = (
                mean_sample.normalized_value
                if mean_sample is not None
                else None
            )

            flags = [
                "model_prediction",
                "coarse_spatial_resolution",
                "not_field_measurement",
            ]

            if primary.normalized_value is None:

                flags.append(
                    "primary_value_unavailable"
                )

            if (
                lower is None
                or median is None
                or upper is None
            ):

                flags.append(
                    "prediction_interval_incomplete"
                )

            elif not (
                lower <= median <= upper
            ):

                flags.append(
                    "prediction_quantile_order_invalid"
                )

            estimates.append(
                SoilPropertyEstimate(
                    code=code,
                    depth=depth,
                    primary_statistic=definition.primary_statistic,
                    primary_value=primary.normalized_value,
                    median=median,
                    mean=mean,
                    lower_quantile=lower,
                    upper_quantile=upper,
                    unit=definition.canonical_unit,
                    quality_flags=tuple(flags),
                )
            )

        indexed = {
            estimate.code: estimate
            for estimate in estimates
        }

        texture_total, texture_valid = (
            assess_texture(
                indexed["sand"].primary_value,
                indexed["silt"].primary_value,
                indexed["clay"].primary_value,
            )
        )

        batch = SoilAcquisitionBatch(
            latitude=latitude,
            longitude=longitude,
            depth=depth,
            acquired_at=datetime.now(timezone.utc),
            estimates=tuple(estimates),
            rasters=tuple(rasters),
            texture_total=texture_total,
            texture_composition_valid=texture_valid,
        )

        return apply_coverage_quality_policy(batch)
