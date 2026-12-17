import httpx
import pytest

from app.services.terrain.copernicus_dem_adapter import (
    CopernicusDEMAdapter,
    TerrainAcquisitionError,
    plan_acquisition,
    tile_name,
)


def polygon(west, south, east, north):

    return {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }


def test_india_tile_name():

    assert tile_name(10, 77) == (
        "Copernicus_DSM_COG_10_N10_00_E077_00_DEM"
    )


def test_southern_western_tile_name():

    assert tile_name(-12, -58) == (
        "Copernicus_DSM_COG_10_S12_00_W058_00_DEM"
    )


def test_single_tile_plan():

    result = plan_acquisition(
        polygon(
            77.495,
            10.495,
            77.505,
            10.505,
        )
    )

    assert len(result["tiles"]) == 1

    assert result["tiles"][0] == tile_name(
        10,
        77,
    )


def test_cross_tile_plan():

    result = plan_acquisition(
        polygon(
            77.995,
            10.495,
            78.005,
            10.505,
        )
    )

    assert set(result["tiles"]) == {
        tile_name(10, 77),
        tile_name(10, 78),
    }


def test_high_latitude_rejected():

    with pytest.raises(
        TerrainAcquisitionError
    ):

        plan_acquisition(
            polygon(
                10,
                60,
                10.01,
                60.01,
            )
        )


def test_excessive_analysis_window_rejected():

    with pytest.raises(
        TerrainAcquisitionError
    ):

        plan_acquisition(
            polygon(
                77,
                10,
                79,
                12,
            )
        )


def test_nonpolygon_geometry_rejected():

    with pytest.raises(
        TerrainAcquisitionError
    ):

        plan_acquisition({
            "type": "Point",
            "coordinates": [77.5, 10.5],
        })


def test_coordinate_sharing_confirmation(tmp_path):

    def handler(request):

        pytest.fail(
            "Network request should not occur."
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = CopernicusDEMAdapter(
            client
        )

        with pytest.raises(
            TerrainAcquisitionError,
            match="confirmation",
        ):

            adapter.fetch_field(
                polygon(
                    77.495,
                    10.495,
                    77.505,
                    10.505,
                ),
                tmp_path,
            )


def test_missing_dem_tile_not_treated_as_zero(tmp_path):

    def handler(request):

        return httpx.Response(404)

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = CopernicusDEMAdapter(
            client
        )

        with pytest.raises(
            TerrainAcquisitionError,
            match="unavailable",
        ):

            adapter._download_tile(
                tile_name(10, 77),
                tmp_path,
            )
