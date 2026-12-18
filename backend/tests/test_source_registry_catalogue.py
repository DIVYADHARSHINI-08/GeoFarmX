from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.mapping import (
    map_source_metadata,
    map_source_variables,
)

from app.services.source_registry.metadata import (
    RegistryStatus,
    AccessStatus,
    LicenseStatus,
    SourceCategory,
    CoverageScope,
)

from app.services.source_registry.seed import (
    validate_catalogue,
)


def test_catalogue_contains_expected_sources():

    catalogue = build_catalogue()

    assert len(catalogue) == 12

    assert {
        source.source_code
        for source in catalogue
    } == {
        "copernicus_dem_glo30",
        "era5_land_hourly",
        "fao_gaez_v5",
        "geoboundaries_india",
        "hydrobasins_global",
        "india_soil_health_card",
        "nwic_india_administrative",
        "open_meteo_forecast",
        "sentinel2_l2a",
        "soilgrids_global",
        "open_meteo_era5_land_daily",
        "open_meteo_era5_daily",
    }



def test_catalogue_codes_are_unique():

    catalogue = build_catalogue()

    codes = [
        source.source_code
        for source in catalogue
    ]

    assert len(codes) == len(set(codes))


def test_all_sources_are_candidates():

    catalogue = build_catalogue()

    assert all(
        source.status == RegistryStatus.CANDIDATE
        for source in catalogue
    )


def test_access_is_not_prematurely_verified():

    catalogue = build_catalogue()

    assert all(
        source.access_status == AccessStatus.UNVERIFIED
        for source in catalogue
    )


def test_licensing_requires_review():

    catalogue = build_catalogue()

    assert all(
        source.license_status == LicenseStatus.UNVERIFIED
        for source in catalogue
    )


def test_all_sources_include_variables():

    catalogue = build_catalogue()

    assert all(
        len(source.variables) > 0
        for source in catalogue
    )


def test_catalogue_supports_india():

    catalogue = build_catalogue()

    indian_sources = [
        source
        for source in catalogue
        if source.coverage.scope
        == CoverageScope.COUNTRY
    ]

    assert len(indian_sources) == 3

    assert {
        source.source_code
        for source in indian_sources
    } == {
        "nwic_india_administrative",
        "geoboundaries_india",
        "india_soil_health_card",
    }

    assert all(
        source.coverage.country_codes == ("IN",)
        for source in indian_sources
    )


def test_source_category_coverage():

    catalogue = build_catalogue()

    categories = {
        source.category
        for source in catalogue
    }

    assert SourceCategory.WEATHER in categories

    assert SourceCategory.CLIMATE in categories

    assert SourceCategory.SATELLITE in categories

    assert SourceCategory.SOIL in categories

    assert SourceCategory.TERRAIN in categories

    assert SourceCategory.WATER in categories

    assert SourceCategory.CROP in categories

    assert SourceCategory.ADMINISTRATIVE in categories


def test_catalogue_database_mapping():

    catalogue = build_catalogue()

    for metadata in catalogue:

        values = map_source_metadata(metadata)

        variables = map_source_variables(metadata)

        assert values["is_enabled"] is False

        assert values["code"] == metadata.source_code

        assert len(variables) > 0


def test_catalogue_validation():

    catalogue = validate_catalogue()

    assert len(catalogue) == 12

    assert {
        source.source_code
        for source in catalogue
    } == {
        "copernicus_dem_glo30",
        "era5_land_hourly",
        "fao_gaez_v5",
        "geoboundaries_india",
        "hydrobasins_global",
        "india_soil_health_card",
        "nwic_india_administrative",
        "open_meteo_forecast",
        "sentinel2_l2a",
        "soilgrids_global",
        "open_meteo_era5_land_daily",
        "open_meteo_era5_daily",
    }
