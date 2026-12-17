import json

from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.terrain.copernicus_dem_adapter import (
    DEM_ENDPOINT,
    SOURCE_CODE,
    TerrainAcquisitionError,
    TerrainTile,
    tile_name,
)

from app.services.terrain.terrain_asset_store import (
    TerrainTileStore,
)

from app.services.terrain.terrain_processing import (
    PROCESSING_VERSION,
    summarize_values,
)

from app.services.terrain.terrain_persistence import (
    DEM_LICENSE_IDENTIFIER,
    TERRAIN_VARIABLES,
    TerrainPersistenceService,
    validate_analysis,
)


def make_analysis():

    return {
        "processing_version": PROCESSING_VERSION,
        "selected_pixel_count": 3,
        "elevation": summarize_values(
            [290, 294, 298]
        ),
        "slope_degrees": summarize_values(
            [1, 2, 3]
        ),
        "aspect_degrees": {
            "count": 3,
            "mean_direction": 270,
            "resultant_length": 0.9,
        },
        "valid_elevation_fraction": 1.0,
        "valid_slope_fraction": 1.0,
        "valid_aspect_fraction": 1.0,
        "quality_flags": [
            "digital_surface_model",
        ],
    }


def make_service(tmp_path):

    session = MagicMock()

    session.scalar.return_value = datetime.now(
        timezone.utc
    )

    def assign_acquisition_id(acquisition):

        acquisition.id = uuid4()

    session.add.side_effect = (
        assign_acquisition_id
    )

    adapter = MagicMock()

    root = tmp_path / "assets"

    service = TerrainPersistenceService(
        session,
        adapter,
        AcquisitionAssetStore(root),
        TerrainTileStore(root),
    )

    source = SimpleNamespace(
        id=uuid4(),
        code=SOURCE_CODE,
        provider="Copernicus",
        dataset_version="AWS GLO-30 2021",
        category="terrain",
        access_method="download",
        coverage_scope="global",
        access_status="available",
        license_status="permitted",
        license_identifier=DEM_LICENSE_IDENTIFIER,
        license_checked_at=datetime.now(timezone.utc),
        attribution="Synthetic test attribution",
        endpoint_url=DEM_ENDPOINT,
        is_enabled=True,
    )

    service.repository = MagicMock()

    service.repository.get_by_code.return_value = source

    service.repository.list_variables.return_value = [
        SimpleNamespace(
            id=uuid4(),
            code=code,
            native_unit=definition["unit"],
            canonical_unit=definition["unit"],
            evidence_type="derived_indicator",
            data_kind="numeric",
            is_enabled=True,
        )
        for code, definition in TERRAIN_VARIABLES.items()
    ]

    service._get_geometry = MagicMock(
        return_value={
            "type": "Polygon",
            "coordinates": [[
                [77.495, 10.495],
                [77.505, 10.495],
                [77.505, 10.505],
                [77.495, 10.505],
                [77.495, 10.495],
            ]],
        }
    )

    tile_id = tile_name(10, 77)

    payload = b"synthetic-terrain-raster"

    path = tmp_path / "original.tif"

    path.write_bytes(payload)

    tile = TerrainTile(
        tile_id=tile_id,
        url=f"{DEM_ENDPOINT}/{tile_id}/{tile_id}.tif",
        path=path,
        checksum=sha256(payload).hexdigest(),
        size_bytes=len(payload),
    )

    adapter.fetch_field.return_value = {
        "source_code": SOURCE_CODE,
        "dataset_type": "digital_surface_model",
        "horizontal_crs": "EPSG:4326",
        "vertical_reference": "EGM2008",
        "nominal_resolution_m": 30,
        "native_resolution_degrees": 1 / 3600,
        "tiles": [tile],
        "analysis": make_analysis(),
    }

    return service, session, adapter, source


def test_valid_terrain_analysis():

    validate_analysis(
        make_analysis()
    )


def test_invalid_slope_rejected():

    analysis = make_analysis()

    analysis["slope_degrees"]["mean"] = 95

    with pytest.raises(
        TerrainAcquisitionError
    ):

        validate_analysis(analysis)


def test_successful_terrain_persistence(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "succeeded"

    assert acquisition.payload_sha256 is not None

    observations = session.add_all.call_args.args[0]

    assert len(observations) == 3

    indexed = {
        item.variable_code_snapshot: item
        for item in observations
    }

    assert indexed["elevation"].numeric_value == 294

    assert indexed["slope"].numeric_value == 2

    assert indexed["aspect"].numeric_value == 270

    assert all(
        item.evidence_type == "derived_indicator"
        for item in observations
    )

    manifest_path = (
        service.asset_store.root
        / acquisition.asset_reference
    )

    manifest = json.loads(
        manifest_path.read_bytes()
    )

    assert len(manifest["data"]["tiles"]) == 1

    session.commit.assert_not_called()


def test_disabled_source_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    source.is_enabled = False

    with pytest.raises(
        TerrainAcquisitionError,
        match="eligible",
    ):

        service.acquire(
            boundary_id=uuid4(),
            coordinate_sharing_confirmed=True,
        )

    adapter.fetch_field.assert_not_called()


def test_coordinate_consent_required(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    with pytest.raises(
        TerrainAcquisitionError,
        match="confirmation",
    ):

        service.acquire(
            boundary_id=uuid4(),
        )

    adapter.fetch_field.assert_not_called()


def test_missing_aspect_preserved(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    analysis = (
        adapter.fetch_field.return_value["analysis"]
    )

    analysis["aspect_degrees"] = {
        "count": 0,
        "mean_direction": None,
        "resultant_length": None,
    }

    analysis["valid_aspect_fraction"] = 0.0

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "succeeded"

    observations = session.add_all.call_args.args[0]

    aspect = next(
        item
        for item in observations
        if item.variable_code_snapshot == "aspect"
    )

    assert aspect.numeric_value is None

    assert aspect.value_status == "missing"

    assert aspect.quality_status == "poor"


def test_provider_failure_recorded(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    adapter.fetch_field.side_effect = (
        TerrainAcquisitionError("Test failure")
    )

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "failed"

    assert acquisition.error_code == (
        "terrain_acquisition_failure"
    )

    session.add_all.assert_not_called()


def test_no_elevation_coverage_persisted_as_no_data(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    analysis = (
        adapter.fetch_field.return_value["analysis"]
    )

    analysis["elevation"] = summarize_values([])

    analysis["slope_degrees"] = summarize_values([])

    analysis["aspect_degrees"] = {
        "count": 0,
        "mean_direction": None,
        "resultant_length": None,
    }

    analysis["valid_elevation_fraction"] = 0.0

    analysis["valid_slope_fraction"] = 0.0

    analysis["valid_aspect_fraction"] = 0.0

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "no_data"

    assert acquisition.asset_reference is not None

    observations = session.add_all.call_args.args[0]

    assert len(observations) == 3

    assert all(
        observation.numeric_value is None
        and observation.value_status == "missing"
        for observation in observations
    )
