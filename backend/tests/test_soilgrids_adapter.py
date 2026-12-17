from hashlib import sha256

import httpx
import numpy as np
import pytest

from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from app.services.soil.soilgrids_adapter import (
    NATIVE_CRS,
    SoilGridsAdapter,
    SoilGridsError,
    assess_texture,
    create_bounds,
    normalize_value,
)


@pytest.mark.parametrize(
    "code,raw,expected",
    [
        ("phh2o", 67, 6.7),
        ("soc", 136, 13.6),
        ("clay", 204, 20.4),
        ("sand", 461, 46.1),
        ("silt", 182, 18.2),
        ("nitrogen", 120, 1.2),
    ],
)
def test_unit_conversion(
    code,
    raw,
    expected,
):

    assert normalize_value(
        code,
        raw,
    ) == pytest.approx(expected)


def test_invalid_ph_rejected():

    with pytest.raises(ValueError):

        normalize_value(
            "phh2o",
            150,
        )


def test_invalid_texture_rejected():

    with pytest.raises(ValueError):

        normalize_value(
            "sand",
            1100,
        )


def test_missing_texture():

    total, valid = assess_texture(
        None,
        25.3,
        29.9,
    )

    assert total is None

    assert valid is False


def test_median_texture_closure_failure():

    total, valid = assess_texture(
        46.1,
        18.2,
        20.4,
    )

    assert total == pytest.approx(84.7)

    assert valid is False


def test_mean_texture_closure_passes():

    total, valid = assess_texture(
        44.9,
        25.3,
        29.9,
    )

    assert total == pytest.approx(100.1)

    assert valid is True


def test_invalid_coordinates():

    with pytest.raises(SoilGridsError):

        create_bounds(
            91,
            77.5,
        )


def test_consent_required():

    def handler(request):

        pytest.fail(
            "External request must not occur without consent."
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = SoilGridsAdapter(
            client,
            request_delay_seconds=0,
        )

        with pytest.raises(
            SoilGridsError,
            match="confirmation",
        ):

            adapter.fetch_depth(
                latitude=10.5,
                longitude=77.5,
                depth="0-5cm",
            )


def test_invalid_depth():

    with httpx.Client() as client:

        adapter = SoilGridsAdapter(
            client
        )

        with pytest.raises(
            SoilGridsError,
            match="depth",
        ):

            adapter.fetch_depth(
                latitude=10.5,
                longitude=77.5,
                depth="0-10cm",
                coordinate_sharing_confirmed=True,
            )


def create_raster(value):

    west, south, east, north = create_bounds(
        10.5,
        77.5,
    )

    array = np.full(
        (8, 8),
        value,
        dtype="int16",
    )

    with MemoryFile() as memory:

        with memory.open(
            driver="GTiff",
            width=8,
            height=8,
            count=1,
            dtype="int16",
            crs=NATIVE_CRS.to_wkt(),
            transform=from_origin(
                west,
                north,
                250,
                250,
            ),
            nodata=-32768,
        ) as dataset:

            dataset.write(
                array,
                1,
            )

        return memory.read()


def test_complete_depth_acquisition():

    raw_values = {
        "phh2o": (48, 67, 89),
        "soc": (80, 136, 200),
        "nitrogen": (80, 120, 200),
        "sand": (200, 461, 700, 449),
        "silt": (100, 182, 400, 253),
        "clay": (100, 204, 500, 299),
    }

    statistic_indexes = {
        "Q0.05": 0,
        "Q0.5": 1,
        "Q0.95": 2,
        "mean": 3,
    }

    requests = []

    def handler(request):

        coverage = request.url.params[
            "COVERAGEID"
        ]

        property_code, depth, statistic = (
            coverage.split("_")
        )

        assert depth == "0-5cm"

        requests.append(coverage)

        value = raw_values[
            property_code
        ][
            statistic_indexes[statistic]
        ]

        return httpx.Response(
            200,
            content=create_raster(value),
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = SoilGridsAdapter(
            client,
            request_delay_seconds=0,
        )

        batch = adapter.fetch_depth(
            latitude=10.5,
            longitude=77.5,
            depth="0-5cm",
            coordinate_sharing_confirmed=True,
        )

    assert len(requests) == 21

    assert len(batch.rasters) == 21

    assert len(batch.estimates) == 6

    assert batch.texture_composition_valid

    assert batch.texture_total == pytest.approx(
        100.1
    )

    estimates = {
        item.code: item
        for item in batch.estimates
    }

    assert estimates["sand"].primary_value == 44.9

    assert estimates["sand"].median == 46.1

    assert estimates["phh2o"].primary_value == 6.7

    assert estimates["phh2o"].lower_quantile == 4.8

    assert estimates["phh2o"].upper_quantile == 8.9

    assert batch.evidence_type == "model_prediction"

    assert batch.temporal_kind == "static"

    assert batch.spatial_support == "grid_cell"

    for raster in batch.rasters:

        assert raster.checksum == sha256(
            raster.payload
        ).hexdigest()


def test_nodata_preserved():

    with httpx.Client() as client:

        adapter = SoilGridsAdapter(
            client
        )

        sample = adapter._sample_raster(
            property_code="phh2o",
            depth="0-5cm",
            statistic="Q0.5",
            latitude=10.5,
            longitude=77.5,
            payload=create_raster(-32768),
        )

    assert sample.normalized_value is None

    assert sample.value_status == "missing"


def test_http_failure():

    def handler(request):

        return httpx.Response(503)

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = SoilGridsAdapter(
            client,
            request_delay_seconds=0,
        )

        with pytest.raises(
            SoilGridsError,
            match="request failed",
        ):

            adapter.fetch_depth(
                latitude=10.5,
                longitude=77.5,
                depth="0-5cm",
                coordinate_sharing_confirmed=True,
            )


@pytest.mark.parametrize(
    "suspected_missing",
    [True, False],
)
def test_unmarked_zero_coverage_policy(suspected_missing):

    raw_values = {
        "phh2o": 67,
        "soc": 0,
        "nitrogen": 120,
        "sand": 450,
        "silt": 250,
        "clay": 300,
    }

    def handler(request):

        coverage = request.url.params["COVERAGEID"]

        code = coverage.split("_")[0]

        if suspected_missing:

            value = 0

        else:

            value = raw_values[code]

        return httpx.Response(
            200,
            content=create_raster(value),
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = SoilGridsAdapter(
            client,
            request_delay_seconds=0,
        )

        batch = adapter.fetch_depth(
            latitude=10.5,
            longitude=77.5,
            depth="0-5cm",
            coordinate_sharing_confirmed=True,
        )

    assert len(batch.estimates) == 6
    assert len(batch.rasters) == 21

    estimates = {
        item.code: item
        for item in batch.estimates
    }

    if suspected_missing:

        assert batch.texture_total is None
        assert batch.texture_composition_valid is False

        for estimate in batch.estimates:

            assert estimate.primary_value is None

            assert estimate.lower_quantile is None

            assert estimate.upper_quantile is None

            assert (
                "suspected_unmarked_no_coverage"
                in estimate.quality_flags
            )

        for raster in batch.rasters:

            assert raster.native_value == 0

            assert raster.normalized_value is None

            assert raster.value_status == "missing"

            assert raster.missing_reason is not None

            assert sha256(
                raster.payload
            ).hexdigest() == raster.checksum

    else:

        assert estimates["soc"].primary_value == 0

        assert estimates["phh2o"].primary_value == 6.7

        assert batch.texture_total == pytest.approx(100)

        assert batch.texture_composition_valid is True

