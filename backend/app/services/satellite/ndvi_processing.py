"""
Provenance-aware Sentinel-2 NDVI processing.

Processes aligned reflectance rasters and scene
classification masks without fabricating missing data.
"""

from dataclasses import dataclass

import numpy as np


PROCESSING_VERSION = "ndvi_processing_v1"

DEFAULT_MIN_VALID_FRACTION = 0.80

DEFAULT_MIN_VALID_PIXELS = 9

ALLOWED_SCL_CLASSES = (4, 5)

CLOUD_SHADOW_CLASSES = (2, 3, 8, 9, 10)


@dataclass(frozen=True)
class BandEncoding:

    scale: float

    offset: float

    nodata: float | None = 0

    def __post_init__(self):

        if not np.isfinite(self.scale):

            raise ValueError(
                "Scale must be finite."
            )

        if self.scale <= 0:

            raise ValueError(
                "Scale must be positive."
            )

        if not np.isfinite(self.offset):

            raise ValueError(
                "Offset must be finite."
            )

        if self.nodata is not None:

            if not np.isfinite(self.nodata):

                raise ValueError(
                    "No-data value must be finite or None."
                )


@dataclass
class NDVIResult:

    analysis: dict

    ndvi: np.ndarray


def as_float_array(values):

    return np.ma.asarray(
        values,
        dtype=np.float64,
    ).filled(np.nan)


def summarize_ndvi(values):

    if values.size == 0:

        return None

    return {
        "minimum": float(np.min(values)),
        "maximum": float(np.max(values)),
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "standard_deviation": float(np.std(values)),
        "p10": float(np.percentile(values, 10)),
        "p90": float(np.percentile(values, 90)),
    }


def process_ndvi(
    red_raw,
    nir_raw,
    scl,
    field_mask,
    *,
    red_encoding: BandEncoding,
    nir_encoding: BandEncoding,
    min_valid_fraction=DEFAULT_MIN_VALID_FRACTION,
    min_valid_pixels=DEFAULT_MIN_VALID_PIXELS,
):

    if not np.isfinite(min_valid_fraction):

        raise ValueError(
            "Minimum valid fraction must be finite."
        )

    if not 0 <= min_valid_fraction <= 1:

        raise ValueError(
            "Minimum valid fraction must be between 0 and 1."
        )

    if (
        not isinstance(min_valid_pixels, int)
        or isinstance(min_valid_pixels, bool)
        or min_valid_pixels < 1
    ):

        raise ValueError(
            "Minimum valid pixel count must be a positive integer."
        )

    red_raw = as_float_array(red_raw)

    nir_raw = as_float_array(nir_raw)

    scl = as_float_array(scl)

    field_mask = np.asarray(field_mask)

    if field_mask.dtype != np.bool_:

        raise ValueError(
            "Field mask must contain boolean values."
        )

    if (
        red_raw.ndim != 2
        or nir_raw.ndim != 2
        or scl.ndim != 2
        or field_mask.ndim != 2
    ):

        raise ValueError(
            "All input arrays must be two-dimensional."
        )

    if not (
        red_raw.shape
        == nir_raw.shape
        == scl.shape
        == field_mask.shape
    ):

        raise ValueError(
            "Input raster grid shapes must match."
        )


    # ================================================
    # 1. SPATIAL PIXEL SELECTION
    # ================================================

    selected_count = int(
        np.count_nonzero(field_mask)
    )

    selected_scl = scl[field_mask]

    if np.any(np.isinf(selected_scl)):

        raise ValueError(
            "Invalid SCL classification."
        )

    finite_scl = selected_scl[
        np.isfinite(selected_scl)
    ]

    if np.any(
        ~np.isin(
            finite_scl,
            np.arange(12),
        )
    ):

        raise ValueError(
            "Invalid SCL classification."
        )


    # ================================================
    # 2. LAND CLASSIFICATION AND CLOUD MASKS
    # ================================================

    accepted_land = (
        field_mask
        & np.isin(
            scl,
            ALLOWED_SCL_CLASSES,
        )
    )

    cloud_shadow = (
        field_mask
        & np.isin(
            scl,
            CLOUD_SHADOW_CLASSES,
        )
    )

    land_count = int(
        np.count_nonzero(accepted_land)
    )

    classifications = {}

    codes, counts = np.unique(
        finite_scl,
        return_counts=True,
    )

    for code, count in zip(codes, counts):

        classifications[str(int(code))] = int(count)

    missing_scl_count = int(
        np.count_nonzero(
            field_mask & ~np.isfinite(scl)
        )
    )

    if missing_scl_count:

        classifications["missing"] = missing_scl_count


    # ================================================
    # 3. ORIGINAL RASTER NO-DATA MASK
    # ================================================

    raw_valid = (
        np.isfinite(red_raw)
        & np.isfinite(nir_raw)
    )

    if red_encoding.nodata is not None:

        raw_valid &= (
            red_raw != red_encoding.nodata
        )

    if nir_encoding.nodata is not None:

        raw_valid &= (
            nir_raw != nir_encoding.nodata
        )

    raw_land = (
        accepted_land & raw_valid
    )

    raw_missing = (
        accepted_land & ~raw_valid
    )


    # ================================================
    # 4. METADATA-DRIVEN REFLECTANCE NORMALIZATION
    # ================================================

    with np.errstate(
        invalid="ignore",
        over="ignore",
    ):

        red = (
            red_raw * red_encoding.scale
            + red_encoding.offset
        )

        nir = (
            nir_raw * nir_encoding.scale
            + nir_encoding.offset
        )

        denominator = nir + red

    finite_reflectance = (
        np.isfinite(red)
        & np.isfinite(nir)
    )

    negative_reflectance = (
        raw_land
        & finite_reflectance
        & (
            (red < 0)
            | (nir < 0)
        )
    )


    # ================================================
    # 5. VALID NDVI PIXELS
    # ================================================

    valid = (
        raw_land
        & finite_reflectance
        & (red >= 0)
        & (nir >= 0)
        & np.isfinite(denominator)
        & (denominator > 0)
    )

    ndvi = np.full(
        red.shape,
        np.nan,
        dtype=np.float64,
    )

    np.divide(
        nir - red,
        denominator,
        out=ndvi,
        where=valid,
    )

    values = ndvi[valid]

    if values.size:

        if not np.all(np.isfinite(values)):

            raise ValueError(
                "Non-finite NDVI result."
            )

        if np.any(values < -1.00000001):

            raise ValueError(
                "NDVI below valid range."
            )

        if np.any(values > 1.00000001):

            raise ValueError(
                "NDVI above valid range."
            )


    # ================================================
    # 6. QUALITY GOVERNANCE
    # ================================================

    valid_count = int(values.size)

    valid_fraction = (
        float(valid_count / selected_count)
        if selected_count
        else None
    )

    quality_flags = [
        "satellite_derived_indicator",
        "metadata_driven_reflectance_encoding",
        "conservative_scl_land_mask",
        "not_disease_diagnosis",
        "not_direct_field_measurement",
    ]

    if np.any(negative_reflectance):

        quality_flags.append(
            "negative_reflectance_excluded"
        )

    if selected_count == 0:

        status = "no_data"

        quality_flags.append(
            "field_has_no_selected_pixel_centres"
        )

    elif valid_count == 0:

        status = "no_data"

        quality_flags.append(
            "no_usable_ndvi_pixels"
        )

    elif (
        valid_fraction < min_valid_fraction
        or valid_count < min_valid_pixels
    ):

        status = "insufficient_coverage"

        if valid_fraction < min_valid_fraction:

            quality_flags.append(
                "insufficient_valid_pixel_fraction"
            )

        if valid_count < min_valid_pixels:

            quality_flags.append(
                "insufficient_valid_pixel_count"
            )

    else:

        status = "succeeded"


    # ================================================
    # 7. FIELD STATISTICS
    # ================================================

    diagnostic_summary = summarize_ndvi(values)

    publishable = status == "succeeded"

    analysis = {
        "processing_version": PROCESSING_VERSION,
        "status": status,
        "publishable": publishable,
        "selected_pixel_count": selected_count,
        "eligible_land_pixel_count": land_count,
        "valid_pixel_count": valid_count,
        "excluded_pixel_count": (
            selected_count - valid_count
        ),
        "cloud_shadow_pixel_count": int(
            np.count_nonzero(cloud_shadow)
        ),
        "raw_missing_pixel_count": int(
            np.count_nonzero(raw_missing)
        ),
        "negative_reflectance_pixel_count": int(
            np.count_nonzero(negative_reflectance)
        ),
        "other_invalid_land_pixel_count": (
            land_count
            - int(np.count_nonzero(raw_missing))
            - int(np.count_nonzero(negative_reflectance))
            - valid_count
        ),
        "valid_pixel_fraction": valid_fraction,
        "minimum_valid_fraction": min_valid_fraction,
        "minimum_valid_pixels": min_valid_pixels,
        "accepted_scl_classes": list(
            ALLOWED_SCL_CLASSES
        ),
        "scl_class_counts": classifications,
        "summary": (
            diagnostic_summary
            if publishable
            else None
        ),
        "diagnostic_summary": diagnostic_summary,
        "quality_flags": quality_flags,
        "reflectance_encoding": {
            "red": {
                "scale": red_encoding.scale,
                "offset": red_encoding.offset,
                "nodata": red_encoding.nodata,
            },
            "nir": {
                "scale": nir_encoding.scale,
                "offset": nir_encoding.offset,
                "nodata": nir_encoding.nodata,
            },
        },
    }

    # Withhold publishable raster values when minimum
    # field quality requirements are not satisfied.

    if not publishable:

        ndvi.fill(np.nan)

    return NDVIResult(
        analysis=analysis,
        ndvi=ndvi,
    )
