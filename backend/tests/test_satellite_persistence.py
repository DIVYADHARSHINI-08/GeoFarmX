"""Satellite Intelligence persistence unit tests."""

import json

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import numpy as np
import pytest

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.satellite.satellite_asset_store import (
    SatelliteAssetStore,
)

from app.services.satellite.satellite_persistence import (
    SatellitePersistenceService,
    SatellitePersistenceError,
    SOURCE_CODE,
    COLLECTION,
    SATELLITE_ENDPOINT,
    PROCESSING_VERSION,
    ADAPTER_VERSION,
    validate_analysis,
    validate_requested_dates,
)


SCENE_TIME = "2025-02-21T05:26:25+00:00"

GEOMETRY = {
    "type": "Polygon",
    "coordinates": [[
        [77.495, 10.495],
        [77.505, 10.495],
        [77.505, 10.505],
        [77.495, 10.505],
        [77.495, 10.495],
    ]],
}


def make_result(publishable=True):

    transform = (
        10.0, 0.0, 700000.0,
        0.0, -10.0, 1200000.0,
    )

    scl_transform = (
        20.0, 0.0, 700000.0,
        0.0, -20.0, 1200000.0,
    )

    def window(data, affine):

        return {
            "data": np.ma.asarray(data),
            "crs": "EPSG:32643",
            "transform": affine,
            "window": {
                "column_offset": 10,
                "row_offset": 20,
                "width": data.shape[1],
                "height": data.shape[0],
            },
        }

    red = np.full(
        (4, 4),
        1300,
        dtype=np.uint16,
    )

    nir = np.full(
        (4, 4),
        3700,
        dtype=np.uint16,
    )

    scl = np.full(
        (2, 2),
        4,
        dtype=np.uint8,
    )

    valid_count = 16 if publishable else 2

    summary = {
        "minimum": 0.8,
        "maximum": 0.8,
        "mean": 0.8,
        "median": 0.8,
        "standard_deviation": 0.0,
        "p10": 0.8,
        "p90": 0.8,
    }

    return {
        "analysis": {
            "source_code": SOURCE_CODE,
            "collection": COLLECTION,
            "processing_version": PROCESSING_VERSION,
            "adapter_version": ADAPTER_VERSION,
            "scene_id": "synthetic_test_scene",
            "acquisition_time": SCENE_TIME,
            "status": (
                "succeeded"
                if publishable
                else "insufficient_coverage"
            ),
            "publishable": publishable,
            "selected_pixel_count": 16,
            "valid_pixel_count": valid_count,
            "excluded_pixel_count": 16 - valid_count,
            "valid_pixel_fraction": valid_count / 16,
            "minimum_valid_fraction": 0.8,
            "minimum_valid_pixels": 9,
            "accepted_scl_classes": [4, 5],
            "spatial_resolution_m": 10,
            "classification_resolution_m": 20,
            "scl_resampling": "nearest",
            "pixel_selection": "strict_interior_center",
            "scene_cloud_cover": 0.0,
            "search_truncated": False,
            "quality_flags": [
                "satellite_derived_indicator",
                "not_disease_diagnosis",
            ],
            "summary": (
                summary
                if publishable
                else None
            ),
        },
        "provenance": {
            "provider": "Synthetic test only",
            "endpoint": SATELLITE_ENDPOINT,
            "collection": COLLECTION,
            "scene_id": "synthetic_test_scene",
            "acquisition_time": SCENE_TIME,
            "attribution": "Synthetic test fixture",
            "source_support": "native_raster_windows",
            "full_original_asset_downloaded": False,
        },
        "scene": {
            "id": "synthetic_test_scene",
            "collection": COLLECTION,
            "properties": {
                "datetime": SCENE_TIME,
            },
        },
        "source_windows": {
            "red": window(red, transform),
            "nir": window(nir, transform),
            "scl": window(scl, scl_transform),
        },
        "crs": "EPSG:32643",
        "transform": transform,
        "field_mask": np.ones(
            (4, 4),
            dtype=bool,
        ),
        "aligned_scl": np.full(
            (4, 4),
            4,
            dtype=np.uint8,
        ),
        "ndvi": np.full(
            (4, 4),
            0.8 if publishable else np.nan,
            dtype=np.float64,
        ),
    }


def make_service(tmp_path):

    session = MagicMock()

    now = datetime.now(timezone.utc)

    session.scalar.side_effect = [
        json.dumps(GEOMETRY),
        now,
        now,
    ]

    def assign_id(record):

        record.id = uuid4()

    session.add.side_effect = assign_id

    adapter = MagicMock()

    adapter.fetch_field.return_value = make_result()

    asset_store = AcquisitionAssetStore(
        tmp_path
    )

    satellite_store = SatelliteAssetStore(
        tmp_path
    )

    service = SatellitePersistenceService(
        session=session,
        adapter=adapter,
        asset_store=asset_store,
        satellite_store=satellite_store,
    )

    source = SimpleNamespace(
        id=uuid4(),
        code=SOURCE_CODE,
        provider="Synthetic satellite source",
        dataset_version=COLLECTION,
        license_identifier="Test licence",
        license_checked_at=now,
        attribution="Synthetic fixture only",
        access_status="available",
        license_status="permitted",
        is_enabled=True,
        category="satellite",
        access_method="stac",
        coverage_scope="global",
        endpoint_url=SATELLITE_ENDPOINT,
    )

    variable = SimpleNamespace(
        id=uuid4(),
        code="ndvi",
        is_enabled=True,
        data_kind="numeric",
        evidence_type="derived_indicator",
        native_unit="1",
        canonical_unit="1",
    )

    service.repository = MagicMock()

    service.repository.get_by_code.return_value = source

    service.repository.list_variables.return_value = [
        variable
    ]

    return service, session, adapter, source


def acquire(service):

    return service.acquire(
        boundary_id=uuid4(),
        start_date="2025-02-21",
        end_date="2025-02-22",
        coordinate_sharing_confirmed=True,
    )


def observation_from(session):

    return session.add_all.call_args.args[0][0]


def test_valid_analysis():

    timestamp = validate_analysis(
        make_result()
    )

    assert timestamp.year == 2025


def test_valid_date_range():

    start, end = validate_requested_dates(
        "2025-02-21",
        "2025-02-22",
    )

    assert end > start


def test_reversed_date_range():

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_requested_dates(
            "2025-02-22",
            "2025-02-21",
        )


def test_excessive_date_range():

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_requested_dates(
            "2025-01-01",
            "2025-12-31",
        )


def test_wrong_collection():

    result = make_result()

    result["analysis"]["collection"] = (
        "sentinel-2-l2a"
    )

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_invalid_pixel_count():

    result = make_result()

    result["analysis"]["valid_pixel_count"] = 30

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_invalid_pixel_fraction():

    result = make_result()

    result["analysis"]["valid_pixel_fraction"] = 0.3

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_inconsistent_ndvi_summary():

    result = make_result()

    result["analysis"]["summary"]["mean"] = 0.4

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_invalid_publication_decision():

    result = make_result()

    result["analysis"]["publishable"] = False

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_unpublishable_summary_rejected():

    result = make_result(
        publishable=False
    )

    result["analysis"]["summary"] = {
        "mean": 0.8,
    }

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_scene_provenance_mismatch():

    result = make_result()

    result["scene"]["id"] = "wrong_scene"

    with pytest.raises(
        SatellitePersistenceError
    ):

        validate_analysis(result)


def test_successful_persistence(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    acquisition = acquire(service)

    assert acquisition.status == "succeeded"

    assert acquisition.asset_reference

    assert len(acquisition.payload_sha256) == 64

    observation = observation_from(session)

    assert observation.variable_code_snapshot == "ndvi"

    assert observation.numeric_value == 0.8

    assert observation.unit == "1"

    assert observation.acquisition_id == acquisition.id

    assert observation.source_id == source.id

    assert observation.value_status == "present"

    assert observation.evidence_type == "derived_indicator"

    assert observation.spatial_support == "field_aggregate"

    assert observation.processing_metadata[
        "ndvi_asset"
    ] is not None

    assert observation.valid_pixel_fraction == 1.0

    session.commit.assert_not_called()


def test_acquisition_manifest_persisted(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    acquisition = acquire(service)

    path = (
        tmp_path / acquisition.asset_reference
    )

    assert path.is_file()

    document = json.loads(
        path.read_text(encoding="utf-8")
    )

    manifest = document["data"]["manifest"]

    assert service.satellite_store.verify_manifest(
        manifest
    )


def test_historical_acquisition_time_preserved(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    acquire(service)

    observation = observation_from(session)

    assert observation.temporal_kind == "observation"

    assert observation.valid_from == datetime.fromisoformat(
        SCENE_TIME
    )

    assert observation.valid_from == observation.valid_to


def test_insufficient_coverage_persisted(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    adapter.fetch_field.return_value = make_result(
        publishable=False
    )

    acquisition = acquire(service)

    assert acquisition.status == "no_data"

    observation = observation_from(session)

    assert observation.numeric_value is None

    assert observation.value_status == "missing"

    assert observation.quality_status == "poor"

    assert observation.missing_reason

    assert observation.processing_metadata[
        "summary"
    ] is None

    assert observation.processing_metadata[
        "ndvi_asset"
    ] is None

    assert acquisition.asset_reference


def test_disabled_source_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    source.is_enabled = False

    with pytest.raises(
        SatellitePersistenceError
    ):

        acquire(service)

    adapter.fetch_field.assert_not_called()

    session.add.assert_not_called()


def test_unapproved_licence_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    source.license_status = "unknown"

    with pytest.raises(
        SatellitePersistenceError
    ):

        acquire(service)

    adapter.fetch_field.assert_not_called()


def test_wrong_endpoint_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    source.endpoint_url = "https://invalid.example"

    with pytest.raises(
        SatellitePersistenceError
    ):

        acquire(service)

    adapter.fetch_field.assert_not_called()


def test_missing_ndvi_variable_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    service.repository.list_variables.return_value = []

    with pytest.raises(
        SatellitePersistenceError
    ):

        acquire(service)

    adapter.fetch_field.assert_not_called()


def test_coordinate_consent_required(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    with pytest.raises(
        SatellitePersistenceError
    ):

        service.acquire(
            boundary_id=uuid4(),
            start_date="2025-02-21",
            end_date="2025-02-22",
        )

    adapter.fetch_field.assert_not_called()

    session.add.assert_not_called()


def test_provider_failure_recorded(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    adapter.fetch_field.side_effect = RuntimeError(
        "Synthetic provider failure."
    )

    acquisition = acquire(service)

    assert acquisition.status == "failed"

    assert acquisition.error_code == (
        "satellite_acquisition_failure"
    )

    session.add_all.assert_not_called()


def test_invalid_result_failure_recorded(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    result = make_result()

    result["analysis"]["valid_pixel_fraction"] = 0.1

    adapter.fetch_field.return_value = result

    acquisition = acquire(service)

    assert acquisition.status == "failed"

    assert acquisition.error_code == (
        "satellite_asset_failure"
    )

    session.add_all.assert_not_called()


def test_truncated_search_quality_flag(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    result = make_result()

    result["analysis"]["search_truncated"] = True

    adapter.fetch_field.return_value = result

    acquisition = acquire(service)

    assert acquisition.status == "succeeded"

    observation = observation_from(session)

    assert "scene_search_truncated" in (
        observation.quality_flags
    )


def test_scene_outside_requested_dates(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    acquisition = service.acquire(
        boundary_id=uuid4(),
        start_date="2025-03-01",
        end_date="2025-03-02",
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "failed"

    session.add_all.assert_not_called()
