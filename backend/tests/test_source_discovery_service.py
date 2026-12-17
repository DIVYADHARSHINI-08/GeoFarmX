"""
Tests for GeoFarmX Source Discovery orchestration.
"""

from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

from app.models.data_source import DataSource

from app.models.source_variable import SourceVariable

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.schemas.location import LocationResponse

from app.schemas.source_discovery import (
    SourceDiscoveryRequest,
)

from app.services.source_registry.discovery_service import (
    SourceDiscoveryService,
)


def make_location():

    return LocationResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        srid=4326,
        area_m2=10000.0,
        centroid={
            "longitude": 77.7,
            "latitude": 8.7,
        },
        representative_point={
            "longitude": 77.7,
            "latitude": 8.7,
        },
        bounding_box={
            "west": 77.699,
            "south": 8.699,
            "east": 77.701,
            "north": 8.701,
        },
        administrative_context={
            "status": "not_configured",
            "reason": "no_eligible_datasets",
        },
    )


def make_source(
    code,
    variable_codes,
    **overrides,
):

    source_id = uuid4()

    values = {
        "id": source_id,
        "code": code,
        "provider": "Test Provider",
        "dataset_name": "Test Dataset",
        "category": "weather",
        "coverage_scope": "global",
        "access_method": "api",
        "access_status": "available",
        "license_status": "permitted",
        "license_identifier": "Test licence",
        "license_checked_at": datetime.now(
            timezone.utc
        ),
        "priority": 10,
        "is_enabled": True,
    }

    values.update(
        overrides
    )

    source = DataSource(
        **values
    )

    source.variables = [
        SourceVariable(
            id=uuid4(),
            source_id=source_id,
            code=variable_code,
            display_name=variable_code,
            native_unit="test_unit",
            canonical_unit="test_unit",
            data_kind="numeric",
            evidence_type="model_prediction",
            is_enabled=True,
        )
        for variable_code in variable_codes
    ]

    return source


def make_service(sources):

    repository = Mock(
        spec=SourceRegistryRepository
    )

    repository.list_sources_with_variables.return_value = (
        sources
    )

    return SourceDiscoveryService(
        repository
    )


def test_empty_source_registry():

    service = make_service([])

    response = service.discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
        ),
    )

    assert response.eligible_sources == []

    assert response.excluded_sources == []

    assert response.unavailable_variable_codes == [
        "soil_ph"
    ]


def test_eligible_global_source():

    source = make_source(
        "global_weather",
        ["temperature_2m"],
    )

    service = make_service(
        [source]
    )

    response = service.discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert len(
        response.eligible_sources
    ) == 1

    assert response.available_variable_codes == [
        "temperature_2m"
    ]

    assert response.unavailable_variable_codes == []


def test_disabled_source_excluded():

    source = make_source(
        "disabled_weather",
        ["temperature_2m"],
        is_enabled=False,
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert response.eligible_sources == []

    assert "source_disabled" in (
        response.excluded_sources[0]
        .exclusion_reasons
    )

    assert response.available_variable_codes == []

    assert response.unavailable_variable_codes == [
        "temperature_2m"
    ]


def test_country_source_requires_verified_location():

    source = make_source(
        "country_weather",
        ["temperature_2m"],
        coverage_scope="country",
        country_code="IN",
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert response.eligible_sources == []

    assert "coverage_unverified" in (
        response.excluded_sources[0]
        .exclusion_reasons
    )


def test_combined_variable_availability():

    weather = make_source(
        "global_weather",
        ["temperature_2m"],
    )

    soil = make_source(
        "global_soil",
        ["soil_ph"],
        category="soil",
    )

    response = make_service(
        [weather, soil]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
                "soil_ph",
                "elevation",
            ],
        ),
    )

    assert len(
        response.eligible_sources
    ) == 2

    assert response.available_variable_codes == [
        "temperature_2m",
        "soil_ph",
    ]

    assert response.unavailable_variable_codes == [
        "elevation"
    ]


def test_category_filtering():

    source = make_source(
        "global_weather",
        ["temperature_2m"],
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
            categories=["soil"],
        ),
    )

    assert response.eligible_sources == []

    assert "category_not_requested" in (
        response.excluded_sources[0]
        .exclusion_reasons
    )


def test_unregistered_variable():

    source = make_source(
        "global_weather",
        ["temperature_2m"],
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
        ),
    )

    assert "no_matching_variables" in (
        response.excluded_sources[0]
        .exclusion_reasons
    )


def test_duplicate_available_codes_not_returned():

    first = make_source(
        "weather_first",
        ["temperature_2m"],
    )

    second = make_source(
        "weather_second",
        ["temperature_2m"],
    )

    response = make_service(
        [first, second]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert len(
        response.eligible_sources
    ) == 2

    assert response.available_variable_codes == [
        "temperature_2m"
    ]


def test_field_boundary_identity_preserved():

    location = make_location()

    response = make_service(
        []
    ).discover(
        location=location,
        request=SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
        ),
    )

    assert response.farm_id == location.farm_id

    assert response.field_id == location.field_id

    assert response.boundary_id == location.boundary_id

    assert response.boundary_version == (
        location.boundary_version
    )


def test_discovery_does_not_confirm_provider_availability():

    source = make_source(
        "global_weather",
        ["temperature_2m"],
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert not (
        response.provider_availability_confirmed
    )

    assert (
        response.eligible_sources[0]
        .requires_acquisition_check
    )


def test_provenance_preserved():

    source = make_source(
        "global_climate",
        ["temperature_2m"],
        dataset_version="v1",
        attribution="Test attribution",
        spatial_resolution_m=1000,
        temporal_resolution="hourly",
    )

    response = make_service(
        [source]
    ).discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    result = response.eligible_sources[0]

    assert result.source_id == source.id

    assert result.dataset_version == "v1"

    assert result.attribution == "Test attribution"

    assert result.spatial_resolution_m == 1000

    assert result.temporal_resolution == "hourly"


def test_discovery_does_not_modify_source():

    source = make_source(
        "disabled_source",
        ["temperature_2m"],
        is_enabled=False,
    )

    service = make_service(
        [source]
    )

    service.discover(
        location=make_location(),
        request=SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
            ],
        ),
    )

    assert source.is_enabled is False

    service.repository.list_sources_with_variables.assert_called_once_with()