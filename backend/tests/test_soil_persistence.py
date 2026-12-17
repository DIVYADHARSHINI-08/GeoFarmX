import json

from base64 import b64decode
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.soil.soilgrids_adapter import (
    SOIL_PROPERTIES,
    TEXTURE_PROPERTIES,
    WCS_ENDPOINT,
    SoilAcquisitionBatch,
    SoilGridsError,
    SoilPropertyEstimate,
    SoilRasterSample,
    normalize_value,
)

from app.services.soil.soil_persistence import (
    SoilPersistenceService,
    build_soil_asset,
    validate_batch,
)


def make_batch():

    now = datetime.now(timezone.utc)

    raw_values = {
        "phh2o": (48, 67, 89),
        "soc": (80, 136, 200),
        "nitrogen": (80, 120, 200),
        "sand": (200, 461, 700, 449),
        "silt": (100, 182, 400, 253),
        "clay": (100, 204, 500, 299),
    }

    rasters = []

    estimates = []

    for code, definition in SOIL_PROPERTIES.items():

        statistics = [
            "Q0.05",
            "Q0.5",
            "Q0.95",
        ]

        if code in TEXTURE_PROPERTIES:

            statistics.append("mean")

        normalized = {}

        for statistic, raw in zip(
            statistics,
            raw_values[code],
        ):

            value = normalize_value(
                code,
                raw,
            )

            normalized[statistic] = value

            payload = (
                f"synthetic-{code}-{statistic}"
                .encode()
            )

            rasters.append(
                SoilRasterSample(
                    property_code=code,
                    coverage_id=(
                        f"{code}_0-5cm_{statistic}"
                    ),
                    depth="0-5cm",
                    statistic=statistic,
                    native_value=float(raw),
                    normalized_value=value,
                    native_unit=definition.native_unit,
                    canonical_unit=definition.canonical_unit,
                    value_status="present",
                    missing_reason=None,
                    checksum=sha256(payload).hexdigest(),
                    payload=payload,
                    raster_width=8,
                    raster_height=8,
                    resolution_m=250.0,
                    raster_crs_wkt="synthetic-test-crs",
                    affine_transform=(
                        250, 0, 0,
                        0, -250, 0,
                        0, 0, 1,
                    ),
                    sample_row=4,
                    sample_column=4,
                    sampled_at=now,
                )
            )

        estimates.append(
            SoilPropertyEstimate(
                code=code,
                depth="0-5cm",
                primary_statistic=definition.primary_statistic,
                primary_value=normalized[
                    definition.primary_statistic
                ],
                median=normalized["Q0.5"],
                mean=normalized.get("mean"),
                lower_quantile=normalized["Q0.05"],
                upper_quantile=normalized["Q0.95"],
                unit=definition.canonical_unit,
                quality_flags=(
                    "model_prediction",
                    "not_field_measurement",
                ),
            )
        )

    return SoilAcquisitionBatch(
        latitude=10.5,
        longitude=77.5,
        depth="0-5cm",
        acquired_at=now,
        estimates=tuple(estimates),
        rasters=tuple(rasters),
        texture_total=100.1,
        texture_composition_valid=True,
    )


def make_service(tmp_path):

    session = MagicMock()

    session.scalar.return_value = (
        datetime.now(timezone.utc)
    )

    session.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "latitude": 10.5,
        "longitude": 77.5,
    }

    def assign_id(acquisition):

        acquisition.id = uuid4()

    session.add.side_effect = assign_id

    adapter = MagicMock()

    adapter.fetch_depth.return_value = (
        make_batch()
    )

    store = AcquisitionAssetStore(
        tmp_path
    )

    service = SoilPersistenceService(
        session=session,
        adapter=adapter,
        asset_store=store,
    )

    source = SimpleNamespace(
        id=uuid4(),
        code="soilgrids_global",
        provider="Synthetic ISRIC test fixture",
        dataset_version=None,
        license_identifier="CC BY 4.0",
        attribution="Synthetic test only",
        is_enabled=True,
        access_status="available",
        license_status="permitted",
        license_checked_at=datetime.now(timezone.utc),
        access_method="wcs",
        endpoint_url=WCS_ENDPOINT,
        category="soil",
        coverage_scope="global",
    )

    variables = [
        SimpleNamespace(
            id=uuid4(),
            code=code,
            is_enabled=True,
            data_kind="numeric",
            evidence_type="model_prediction",
            native_unit=definition.native_unit,
            canonical_unit=definition.canonical_unit,
        )
        for code, definition in SOIL_PROPERTIES.items()
    ]

    service.repository = MagicMock()

    service.repository.get_by_code.return_value = (
        source
    )

    service.repository.list_variables.return_value = (
        variables
    )

    return service, session, adapter, source


def test_complete_batch():

    batch = make_batch()

    validate_batch(batch)

    assert len(batch.rasters) == 21

    assert len(batch.estimates) == 6


def test_original_raster_bytes_preserved(tmp_path):

    batch = make_batch()

    document = build_soil_asset(
        batch
    )

    store = AcquisitionAssetStore(
        tmp_path
    )

    asset = store.save(document)

    payload = (
        tmp_path / asset.reference
    ).read_bytes()

    assert sha256(payload).hexdigest() == (
        asset.sha256
    )

    decoded = json.loads(payload)

    rasters = decoded["data"]["rasters"]

    assert len(rasters) == 21

    for item in rasters:

        raw = b64decode(
            item["payload_base64"]
        )

        assert sha256(raw).hexdigest() == (
            item["checksum"]
        )


def test_corrupt_raster_rejected():

    batch = make_batch()

    corrupted = replace(
        batch.rasters[0],
        payload=b"corrupted",
    )

    batch = replace(
        batch,
        rasters=(
            corrupted,
            *batch.rasters[1:],
        ),
    )

    with pytest.raises(
        SoilGridsError,
        match="checksum",
    ):

        validate_batch(batch)


def test_successful_persistence(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    boundary_id = uuid4()

    acquisition = service.acquire(
        boundary_id=boundary_id,
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "succeeded"

    assert acquisition.field_boundary_id == boundary_id

    assert acquisition.payload_sha256 is not None

    observations = (
        session.add_all.call_args.args[0]
    )

    assert len(observations) == 6

    indexed = {
        item.variable_code_snapshot: item
        for item in observations
    }

    assert indexed["sand"].numeric_value == 44.9

    assert indexed["sand"].processing_metadata[
        "median"
    ] == 46.1

    assert indexed["sand"].processing_metadata[
        "primary_statistic"
    ] == "mean"

    assert indexed["phh2o"].numeric_value == 6.7

    assert indexed["phh2o"].processing_metadata[
        "lower_quantile"
    ] == 4.8

    for observation in observations:

        assert observation.temporal_kind == "static"

        assert observation.valid_from is None

        assert observation.valid_to is None

        assert observation.evidence_type == "model_prediction"

        assert observation.spatial_support == "grid_cell"

        assert observation.acquisition_id == acquisition.id

    session.commit.assert_not_called()


def test_disabled_source_rejected(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    source.is_enabled = False

    with pytest.raises(
        SoilGridsError,
        match="not eligible",
    ):

        service.acquire(
            boundary_id=uuid4(),
            coordinate_sharing_confirmed=True,
        )

    adapter.fetch_depth.assert_not_called()

    session.add.assert_not_called()


def test_coordinate_sharing_required(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    with pytest.raises(
        SoilGridsError,
        match="confirmation",
    ):

        service.acquire(
            boundary_id=uuid4(),
        )

    adapter.fetch_depth.assert_not_called()


def test_provider_failure_recorded(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    adapter.fetch_depth.side_effect = (
        SoilGridsError("Test provider failure")
    )

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "failed"

    assert acquisition.error_code == (
        "soilgrids_acquisition_failure"
    )

    session.add_all.assert_not_called()


def test_suspected_zero_coverage_persisted_as_no_data(tmp_path):

    service, session, adapter, source = (
        make_service(tmp_path)
    )

    batch = make_batch()

    zero_batch = replace(
        batch,
        rasters=tuple(
            replace(
                raster,
                native_value=0.0,
                normalized_value=0.0,
            )
            for raster in batch.rasters
        ),
        estimates=tuple(
            replace(
                estimate,
                primary_value=0.0,
                median=0.0,
                mean=(
                    0.0
                    if estimate.mean is not None
                    else None
                ),
                lower_quantile=0.0,
                upper_quantile=0.0,
            )
            for estimate in batch.estimates
        ),
        texture_total=0.0,
        texture_composition_valid=False,
    )

    adapter.fetch_depth.return_value = zero_batch

    acquisition = service.acquire(
        boundary_id=uuid4(),
        coordinate_sharing_confirmed=True,
    )

    assert acquisition.status == "no_data"

    assert acquisition.asset_reference is not None

    assert acquisition.payload_sha256 is not None

    observations = session.add_all.call_args.args[0]

    assert len(observations) == 6

    for observation in observations:

        assert observation.numeric_value is None

        assert observation.value_status == "missing"

        assert observation.quality_status == "poor"

        assert observation.missing_reason is not None

        assert observation.processing_metadata[
            "native_value"
        ] == 0

        assert observation.processing_metadata[
            "interval_valid"
        ] is False

        assert (
            "suspected_unmarked_no_coverage"
            in observation.quality_flags
        )

    session.commit.assert_not_called()

