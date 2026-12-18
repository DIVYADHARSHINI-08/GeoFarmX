"""Hydrological Intelligence API regression tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from geoalchemy2.shape import from_shape

from shapely.geometry import box, Point

from app.api.v1 import (
    hydrology_intelligence as hydro,
    locations,
    soil_intelligence as soil,
)

from app.services.hydrology.hydrology_processing import (
    BasinFeature,
    analyze_field,
)

from app.services.hydrology.hydrology_repository import (
    not_configured_result,
)


FIELD = box(
    77.495,
    10.495,
    77.505,
    10.505,
)


def make_complete_result():

    features = [
        BasinFeature(
            level=6,
            basin_id="4061148830",
            pfaf_id="453802",
            geometry=FIELD,
            sub_basin_area_km2=9054.8,
            upstream_area_km2=9054.8,
        ),
        BasinFeature(
            level=8,
            basin_id="4081150490",
            pfaf_id="45380280",
            geometry=FIELD,
            sub_basin_area_km2=842.3,
            upstream_area_km2=842.3,
        ),
    ]

    result = analyze_field(
        FIELD,
        features,
    )

    result.update({
        "source_code": "hydrobasins_global",
        "region": "asia",
        "repository_version": (
            "hydrology_repository_v1"
        ),
        "spatial_support": (
            "field_polygon_intersection"
        ),
        "dataset_provenance": [],
    })

    for level in result["levels"]:

        dataset_id = str(uuid4())

        result["dataset_provenance"].append({
            "dataset_id": dataset_id,
            "dataset_name": "HydroBASINS",
            "dataset_version": "v1c",
            "region": "asia",
            "basin_level": level["level"],
            "archive_filename": "synthetic.zip",
            "download_url": (
                "https://example.invalid/data"
            ),
            "archive_sha256": "a" * 64,
            "expected_feature_count": 1,
            "actual_feature_count": 1,
            "license_name": "Synthetic test licence",
            "license_url": (
                "https://example.invalid/license"
            ),
            "license_status": "permitted",
            "license_checked_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "attribution": "Synthetic test data",
            "validation_status": "validated",
            "repaired_feature_count": 0,
            "repair_report_sha256": None,
        })

        for basin in level["basins"]:

            basin.update({
                "dataset_id": dataset_id,
                "geometry_repaired": False,
                "geometry_repair": None,
            })

    return result


@pytest.fixture
def api_context(monkeypatch):

    app = FastAPI()

    app.include_router(
        locations.router,
    )

    user_id = uuid4()

    farm_id = uuid4()

    field_id = uuid4()

    boundary_id = uuid4()

    session = MagicMock()

    boundary = SimpleNamespace(
        id=boundary_id,
        field_id=field_id,
        version=1,
        geometry=from_shape(
            FIELD,
            srid=4326,
        ),
    )

    session.get.return_value = boundary

    location_service = MagicMock()

    location_service.get_location.return_value = (
        SimpleNamespace(
            boundary_id=boundary_id,
        )
    )

    monkeypatch.setattr(
        soil,
        "LocationService",
        lambda session: location_service,
    )

    repository = MagicMock(
        return_value=make_complete_result()
    )

    monkeypatch.setattr(
        hydro,
        "analyze_registered_field",
        repository,
    )

    app.dependency_overrides[
        soil.require_farmer
    ] = lambda: SimpleNamespace(
        id=user_id,
    )

    app.dependency_overrides[
        hydro.get_auth_db
    ] = lambda: session

    endpoint = (
        f"/farms/{farm_id}/fields/{field_id}"
        "/location/intelligence/hydrology"
    )

    with TestClient(app) as client:

        yield SimpleNamespace(
            app=app,
            client=client,
            session=session,
            boundary=boundary,
            repository=repository,
            location_service=location_service,
            endpoint=endpoint,
            user_id=user_id,
            farm_id=farm_id,
            field_id=field_id,
            boundary_id=boundary_id,
        )


def test_complete_hydrological_response(
    api_context,
):

    response = api_context.client.get(
        api_context.endpoint,
        params={"boundary_version": 1},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "complete"

    assert result["field_boundary_id"] == str(
        api_context.boundary_id
    )

    assert result["boundary_version"] == 1

    assert len(result["levels"]) == 2

    assert result["hierarchy"][0]["status"] == (
        "verified"
    )

    assert result["levels"][0][
        "dominant_basin_id"
    ] == "4061148830"

    assert result["levels"][1][
        "dominant_basin_id"
    ] == "4081150490"

    assert response.headers["Cache-Control"] == (
        "no-store"
    )


def test_authorized_boundary_used(
    api_context,
):

    response = api_context.client.get(
        api_context.endpoint,
        params={"boundary_version": 1},
    )

    assert response.status_code == 200

    api_context.location_service.get_location.assert_called_once_with(
        owner_id=api_context.user_id,
        farm_id=api_context.farm_id,
        field_id=api_context.field_id,
        boundary_version=1,
    )

    api_context.session.get.assert_called_once_with(
        hydro.FieldBoundary,
        api_context.boundary_id,
    )

    args, kwargs = (
        api_context.repository.call_args
    )

    assert args[0] is api_context.session

    assert args[1].equals(FIELD)

    assert kwargs["region"] == "asia"


def test_unauthenticated_access_rejected(
    api_context,
):

    del api_context.app.dependency_overrides[
        soil.require_farmer
    ]

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 401

    api_context.repository.assert_not_called()


def test_unauthorized_field_rejected(
    api_context,
):

    api_context.location_service.get_location.side_effect = (
        soil.LocationNotFoundError(
            "Field does not belong to user."
        )
    )

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 404

    api_context.repository.assert_not_called()


def test_missing_boundary_rejected(
    api_context,
):

    api_context.session.get.return_value = None

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 404

    api_context.repository.assert_not_called()


def test_wrong_boundary_field_rejected(
    api_context,
):

    api_context.boundary.field_id = uuid4()

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 404

    api_context.repository.assert_not_called()


def test_invalid_boundary_version_rejected(
    api_context,
):

    response = api_context.client.get(
        api_context.endpoint,
        params={"boundary_version": 0},
    )

    assert response.status_code == 422

    api_context.repository.assert_not_called()


def test_unsupported_geometry_rejected(
    api_context,
):

    api_context.boundary.geometry = from_shape(
        Point(77.5, 10.5),
        srid=4326,
    )

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 422

    api_context.repository.assert_not_called()


def test_unconfigured_source_is_not_zero_coverage(
    api_context,
):

    api_context.repository.return_value = (
        not_configured_result(
            FIELD,
            "asia",
        )
    )

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "not_configured"

    assert result["dataset_provenance"] == []

    assert all(
        item["combined_coverage_percent"] is None
        for item in result["levels"]
    )


def test_repository_error_sanitized(
    api_context,
):

    api_context.repository.side_effect = (
        ValueError("Internal private diagnostic")
    )

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 503

    assert "Internal private diagnostic" not in (
        response.text
    )


def test_internal_metadata_excluded(
    api_context,
):

    result = make_complete_result()

    result["internal_path"] = (
        "C:/private/hydrobasins"
    )

    result["dataset_provenance"][0][
        "local_asset_path"
    ] = "C:/private/archive.zip"

    api_context.repository.return_value = result

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 200

    assert "internal_path" not in response.json()

    assert (
        "local_asset_path"
        not in response.json()[
            "dataset_provenance"
        ][0]
    )


def test_no_database_writes(
    api_context,
):

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 200

    api_context.session.add.assert_not_called()

    api_context.session.delete.assert_not_called()

    api_context.session.commit.assert_not_called()

    api_context.session.flush.assert_not_called()


def test_interpretation_limitations_preserved(
    api_context,
):

    response = api_context.client.get(
        api_context.endpoint
    )

    assert response.status_code == 200

    result = response.json()

    limitations = " ".join(
        result["interpretation_limitations"]
    )

    assert "groundwater" in limitations

    assert "flooding" in limitations

    assert "ground-truth" in limitations

    assert (
        "not_direct_water_availability_measurement"
        in result["quality_flags"]
    )
