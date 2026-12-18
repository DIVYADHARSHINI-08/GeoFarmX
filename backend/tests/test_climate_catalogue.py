from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.mapping import (
    map_source_metadata,
    map_source_variables,
)

from app.services.source_registry.climate_catalogue import (
    ERA5_SOURCE_CODE,
    ERA5_LAND_SOURCE_CODE,
    HISTORICAL_ENDPOINT,
)

from app.services.climate.historical_climate_adapter import (
    MODEL_CONFIGURATIONS,
)


def catalogue():

    return {

        item.source_code: item

        for item in build_catalogue()

    }


def test_climate_candidates_exist():

    sources = catalogue()

    assert ERA5_SOURCE_CODE in sources

    assert ERA5_LAND_SOURCE_CODE in sources


def test_unique_catalogue_codes():

    sources = build_catalogue()

    codes = [

        source.source_code

        for source in sources

    ]

    assert len(codes) == len(set(codes))


def test_climate_sources_disabled_by_default():

    for code in (

        ERA5_SOURCE_CODE,

        ERA5_LAND_SOURCE_CODE,

    ):

        mapped = map_source_metadata(

            catalogue()[code]

        )

        assert mapped["is_enabled"] is False

        assert mapped["access_status"] == "unknown"

        assert mapped["license_status"] == "unknown"


def test_climate_spatial_resolution():

    land = map_source_metadata(

        catalogue()[ERA5_LAND_SOURCE_CODE]

    )

    atmosphere = map_source_metadata(

        catalogue()[ERA5_SOURCE_CODE]

    )

    assert land["native_spatial_resolution"] == "0.1 degree"

    assert atmosphere["native_spatial_resolution"] == "0.25 degree"

    assert land["spatial_resolution_m"] is None

    assert atmosphere["spatial_resolution_m"] is None


def test_daily_temporal_resolution():

    for code in (

        ERA5_SOURCE_CODE,

        ERA5_LAND_SOURCE_CODE,

    ):

        mapped = map_source_metadata(

            catalogue()[code]

        )

        assert mapped["temporal_resolution"] == "daily"


def test_historical_endpoint():

    for code in (

        ERA5_SOURCE_CODE,

        ERA5_LAND_SOURCE_CODE,

    ):

        mapped = map_source_metadata(

            catalogue()[code]

        )

        assert mapped["endpoint_url"] == HISTORICAL_ENDPOINT


def test_adapter_variable_alignment():

    for model, code in (

        ("era5", ERA5_SOURCE_CODE),

        ("era5_land", ERA5_LAND_SOURCE_CODE),

    ):

        actual = {

            variable["code"]: variable["native_unit"]

            for variable in map_source_variables(

                catalogue()[code]

            )

        }

        assert actual == MODEL_CONFIGURATIONS[

            model

        ]["variables"]


def test_variable_evidence_types():

    for code in (

        ERA5_SOURCE_CODE,

        ERA5_LAND_SOURCE_CODE,

    ):

        for variable in map_source_variables(

            catalogue()[code]

        ):

            assert variable["evidence_type"] == "reanalysis"

            assert variable["data_kind"] == "numeric"


def test_temperature_canonical_units():

    variables = map_source_variables(

        catalogue()[ERA5_LAND_SOURCE_CODE]

    )

    assert len(variables) == 3

    assert all(

        variable["canonical_unit"] == "degC"

        for variable in variables

    )


def test_radiation_canonical_unit():

    variables = {

        variable["code"]: variable

        for variable in map_source_variables(

            catalogue()[ERA5_SOURCE_CODE]

        )

    }

    assert len(variables) == 4

    assert variables["shortwave_radiation_sum"][

        "canonical_unit"

    ] == "MJ/m2"


def test_original_hourly_source_preserved():

    source = catalogue()["era5_land_hourly"]

    assert source.temporal_resolution == "hourly"

    variables = {

        variable["code"]: variable

        for variable in map_source_variables(source)

    }

    assert variables["temperature_2m"]["native_unit"] == "K"


def test_weather_forecast_preserved():

    source = catalogue()["open_meteo_forecast"]

    mapped = map_source_metadata(source)

    assert mapped["category"] == "weather"

    assert mapped["endpoint_url"] == (

        "https://api.open-meteo.com/v1/forecast"

    )
