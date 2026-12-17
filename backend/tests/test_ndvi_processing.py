import json

import numpy as np
import pytest

from app.services.satellite.ndvi_processing import (
    BandEncoding,
    process_ndvi,
)


ENCODING = BandEncoding(
    scale=0.0001,
    offset=-0.1,
    nodata=0,
)


def run_processing(
    red,
    nir,
    scl=None,
    mask=None,
    **kwargs,
):

    red = np.asarray(red)

    nir = np.asarray(nir)

    if scl is None:

        scl = np.full(
            red.shape,
            4,
        )

    if mask is None:

        mask = np.ones(
            red.shape,
            dtype=bool,
        )

    kwargs.setdefault(
        "min_valid_pixels",
        1,
    )

    return process_ndvi(
        red,
        nir,
        np.asarray(scl),
        np.asarray(mask),
        red_encoding=ENCODING,
        nir_encoding=ENCODING,
        **kwargs,
    )


def test_correct_reflectance_offset():

    result = run_processing(
        [[2000]],
        [[4000]],
    )

    assert result.analysis["status"] == "succeeded"

    assert result.ndvi[0, 0] == pytest.approx(0.5)


def test_zero_ndvi_preserved():

    result = run_processing(
        [[2000]],
        [[2000]],
    )

    assert result.ndvi[0, 0] == pytest.approx(0)


def test_negative_ndvi_preserved():

    result = run_processing(
        [[4000]],
        [[2000]],
    )

    assert result.ndvi[0, 0] == pytest.approx(-0.5)


def test_positive_ndvi_limit():

    result = run_processing(
        [[1000]],
        [[4000]],
    )

    assert result.ndvi[0, 0] == pytest.approx(1)


@pytest.mark.parametrize(
    "classification",
    [0, 1, 2, 3, 6, 7, 8, 9, 10, 11],
)
def test_excluded_scl_classes(classification):

    result = run_processing(
        [[2000]],
        [[4000]],
        scl=[[classification]],
    )

    assert result.analysis["valid_pixel_count"] == 0

    assert result.analysis["summary"] is None

    assert not result.analysis["publishable"]

    assert np.isnan(result.ndvi[0, 0])


def test_non_vegetated_land_accepted():

    result = run_processing(
        [[2000]],
        [[4000]],
        scl=[[5]],
    )

    assert result.analysis["valid_pixel_count"] == 1


def test_raw_nodata_excluded():

    result = run_processing(
        [[0]],
        [[4000]],
    )

    assert result.analysis[
        "raw_missing_pixel_count"
    ] == 1

    assert result.analysis["summary"] is None


def test_negative_reflectance_excluded():

    result = run_processing(
        [[338]],
        [[2916]],
    )

    assert result.analysis[
        "negative_reflectance_pixel_count"
    ] == 1

    assert result.analysis["valid_pixel_count"] == 0


def test_zero_denominator_excluded():

    result = run_processing(
        [[1000]],
        [[1000]],
    )

    assert result.analysis["status"] == "no_data"

    assert np.isnan(result.ndvi[0, 0])


def test_nan_values_excluded():

    result = run_processing(
        [[np.nan]],
        [[4000]],
    )

    assert result.analysis["valid_pixel_count"] == 0


def test_field_mask_excludes_outside_pixels():

    result = run_processing(
        [[2000, 2000]],
        [[4000, 8000]],
        mask=[[True, False]],
    )

    assert result.analysis["selected_pixel_count"] == 1

    assert result.analysis["valid_pixel_count"] == 1

    assert np.isnan(result.ndvi[0, 1])


def test_empty_field_has_no_data():

    result = run_processing(
        [[2000]],
        [[4000]],
        mask=[[False]],
    )

    assert result.analysis["status"] == "no_data"

    assert result.analysis["valid_pixel_fraction"] is None


def test_low_coverage_withholds_field_statistics():

    result = run_processing(
        [[2000, 2000, 2000, 2000]],
        [[4000, 4000, 4000, 4000]],
        scl=[[4, 8, 8, 8]],
    )

    assert result.analysis["valid_pixel_count"] == 1

    assert result.analysis[
        "valid_pixel_fraction"
    ] == pytest.approx(0.25)

    assert result.analysis[
        "status"
    ] == "insufficient_coverage"

    assert result.analysis["summary"] is None

    assert result.analysis["diagnostic_summary"] is not None

    assert np.all(np.isnan(result.ndvi))


def test_minimum_pixel_count_required():

    result = run_processing(
        [[2000]],
        [[4000]],
        min_valid_pixels=9,
    )

    assert result.analysis[
        "status"
    ] == "insufficient_coverage"

    assert not result.analysis["publishable"]


def test_valid_field_statistics():

    result = run_processing(
        [[2000, 2000, 2000]],
        [[4000, 2000, 1000]],
    )

    summary = result.analysis["summary"]

    assert summary["minimum"] == pytest.approx(-1)

    assert summary["maximum"] == pytest.approx(0.5)

    assert summary["median"] == pytest.approx(0)

    assert result.analysis["publishable"] is True


def test_invalid_scale_rejected():

    with pytest.raises(ValueError):

        BandEncoding(
            scale=0,
            offset=-0.1,
        )


def test_nonfinite_offset_rejected():

    with pytest.raises(ValueError):

        BandEncoding(
            scale=0.0001,
            offset=np.nan,
        )


def test_mismatched_raster_shapes_rejected():

    with pytest.raises(
        ValueError,
        match="grid shapes",
    ):

        run_processing(
            [[2000]],
            [[4000, 4000]],
        )


def test_invalid_scl_code_rejected():

    with pytest.raises(
        ValueError,
        match="Invalid SCL",
    ):

        run_processing(
            [[2000]],
            [[4000]],
            scl=[[99]],
        )


def test_invalid_quality_threshold_rejected():

    with pytest.raises(ValueError):

        run_processing(
            [[2000]],
            [[4000]],
            min_valid_fraction=1.5,
        )


def test_json_serializable_analysis():

    result = run_processing(
        [[2000]],
        [[4000]],
    )

    json.dumps(
        result.analysis,
        allow_nan=False,
    )


def test_masked_array_nodata_preserved():

    result = process_ndvi(
        np.ma.array(
            [[2000]],
            mask=[[True]],
        ),
        [[4000]],
        [[4]],
        [[True]],
        red_encoding=ENCODING,
        nir_encoding=ENCODING,
        min_valid_pixels=1,
    )

    assert result.analysis["valid_pixel_count"] == 0

    assert np.isnan(result.ndvi[0, 0])
