"""PostgreSQL integration tests for agricultural persistence."""

import os

from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest

from sqlalchemy import func, select, text

from app.db.session import get_session_factory

from app.models.data_source import DataSource
from app.models.source_variable import SourceVariable
from app.models.data_acquisition import DataAcquisition
from app.models.environmental_observation import EnvironmentalObservation

from app.services.agriculture.gaez_processing import (
    analyze_gaez_cells,
)

from app.services.agriculture.gaez_adapter import (
    ADAPTER_VERSION,
    BUCKET,
    PERIODS,
    MANAGEMENT,
    RESOLUTION,
    build_asset_name,
)

from app.services.agriculture.agriculture_asset_store import (
    AgricultureAssetStore,
)

from app.services.agriculture.agriculture_persistence import (
    AgriculturePersistenceService,
    AgriculturePersistenceError,
    SOURCE_CODE,
    VARIABLE_CODE,
    calculate_field_area,
    historical_interval,
)


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_DATABASE_TESTS") != "1",
    reason="PostgreSQL integration tests require explicit approval.",
)


VALIDATION_BOUNDARY_ID = UUID(
    "bf306e75-563a-4e30-b215-8892e7a4b7b7"
)


def snapshot_registry(session):

    source = session.execute(

        text("""
            SELECT *
            FROM data_sources
            WHERE code = :code
        """),

        {"code": SOURCE_CODE},

    ).mappings().one()

    variables = session.execute(

        text("""
            SELECT *
            FROM source_variables
            WHERE source_id = :source_id
            ORDER BY code
        """),

        {"source_id": source["id"]},

    ).mappings().all()

    acquisitions = session.scalar(

        select(func.count())

        .select_from(DataAcquisition)

        .where(
            DataAcquisition.source_id == source["id"]
        )

    )

    observations = session.scalar(

        select(func.count())

        .select_from(EnvironmentalObservation)

        .where(
            EnvironmentalObservation.source_id == source["id"]
        )

    )

    return {
        "source": dict(source),
        "variables": [dict(row) for row in variables],
        "acquisitions": acquisitions,
        "observations": observations,
    }


def make_result(
    field,
    crop,
    period,
    management,
    *,
    class_raw=4,
    continuous_raw=4389,
    coverage=1.0,
):

    area = calculate_field_area(field)

    cells = []

    if coverage > 0:

        cells.append({

            "native_row": 9539,

            "native_column": 30899,

            "class_raw": class_raw,

            "continuous_index_raw": continuous_raw,

            "intersection_m2": area * coverage,

        })

    assets = {}

    for indicator in (
        "class_index",
        "continuous_index",
    ):

        name = build_asset_name(
            indicator,
            crop,
            period,
            management,
        )

        assets[indicator] = {

            "object_name": name,

            "url": (
                "https://storage.googleapis.com/"
                + BUCKET
                + "/"
                + quote(name, safe="/")
            ),

            "generation": "123456789",

            "size_bytes": 1024,

            "crc32c": "AAAAAA==",

        }

    return {

        "cells": cells,

        "analysis": analyze_gaez_cells(
            cells,
            area,
            0.8,
        ),

        "provenance": {

            "source_code": SOURCE_CODE,

            "provider": "FAO / IIASA",

            "dataset_version": "GAEZ v5",

            "adapter_version": ADAPTER_VERSION,

            "crop_code": crop,

            "reference_period": PERIODS[period],

            "climate_model": "AgERA5",

            "scenario": "historical",

            "management": MANAGEMENT[management],

            "resolution_degrees": RESOLUTION,

            "native_crs": "EPSG:4326",

            "area_crs": "EPSG:6933",

            "licence": "CC BY 4.0",

            "evidence_type": "regional_model_estimate",

            "source_generation_pinned": True,

            "full_source_checksum_verified": False,

            "assets": assets,

        },

    }


@pytest.fixture
def context():

    factory = get_session_factory()

    with TemporaryDirectory(
        prefix="geofarmx_gaez_test_"
    ) as asset_root:

        session = factory()

        session.begin()

        baseline = None

        try:

            baseline = snapshot_registry(
                session
            )

            boundary = session.execute(

                text("""
                    SELECT
                        b.id AS boundary_id,
                        f.id AS field_id,
                        fa.id AS farm_id,
                        fa.owner_id

                    FROM field_boundaries AS b

                    JOIN fields AS f
                        ON f.id = b.field_id

                    JOIN farms AS fa
                        ON fa.id = f.farm_id

                    WHERE b.id = :boundary_id
                      AND f.is_active = TRUE
                      AND fa.is_active = TRUE
                """),

                {
                    "boundary_id": VALIDATION_BOUNDARY_ID,
                },

            ).mappings().one()

            source = session.scalar(

                select(DataSource)

                .where(
                    DataSource.code == SOURCE_CODE
                )

                .with_for_update()

            )

            assert source is not None

            # Transaction-local source eligibility.
            # These changes must never be committed.

            source.is_enabled = True

            source.access_status = "available"

            source.license_status = "permitted"

            source.license_identifier = "CC-BY-4.0"

            source.license_checked_at = datetime.now(
                timezone.utc
            )

            source.attribution = (
                "FAO and IIASA GAEZ v5. "
                "Synthetic integration test."
            )

            session.flush()

            variable = session.scalar(

                select(SourceVariable)

                .where(
                    SourceVariable.source_id == source.id,
                    SourceVariable.code == VARIABLE_CODE,
                )

            )

            if variable is None:

                variable = SourceVariable(

                    source_id=source.id,

                    code=VARIABLE_CODE,

                    display_name="GAEZ suitability index",

                    provider_variable_name="RES05-SXX30AS",

                )

                session.add(variable)

            variable.data_kind = "numeric"

            variable.evidence_type = "derived_indicator"

            variable.native_unit = "1"

            variable.canonical_unit = "1"

            variable.is_enabled = True

            session.flush()

            calls = []

            def fake_adapter(
                field,
                crop,
                period,
                management,
                coordinate_sharing_confirmed=False,
            ):

                assert coordinate_sharing_confirmed is True

                calls.append(crop)

                return make_result(
                    field,
                    crop,
                    period,
                    management,
                )

            store = AgricultureAssetStore(
                asset_root
            )

            service = AgriculturePersistenceService(
                session=session,
                asset_store=store,
                adapter=fake_adapter,
            )

            yield {

                "session": session,

                "source": source,

                "variable": variable,

                "service": service,

                "store": store,

                "calls": calls,

                "baseline": baseline,

                "arguments": {

                    **dict(boundary),

                    "crop": "ALF",

                    "period": "HP0120",

                    "management": "LRLM",

                    "coordinate_sharing_confirmed": True,

                },

            }

        finally:

            # Never commit synthetic agricultural data.

            session.rollback()

            session.close()

            if baseline is not None:

                with factory() as verification:

                    assert snapshot_registry(
                        verification
                    ) == baseline, (
                        "Agricultural test data or source "
                        "governance was not restored."
                    )


def acquire(context, **overrides):

    arguments = {
        **context["arguments"],
        **overrides,
    }

    return context["service"].acquire(
        **arguments
    )


def get_observation(context, acquisition):

    return context["session"].scalar(

        select(EnvironmentalObservation)

        .where(
            EnvironmentalObservation.acquisition_id
            == acquisition.id
        )

    )


def set_synthetic_adapter(
    context,
    **result_options,
):

    def adapter(
        field,
        crop,
        period,
        management,
        coordinate_sharing_confirmed=False,
    ):

        assert coordinate_sharing_confirmed is True

        context["calls"].append(crop)

        return make_result(
            field,
            crop,
            period,
            management,
            **result_options,
        )

    context["service"].adapter = adapter


def assert_no_acquisitions_created(context):

    session = context["session"]

    count = session.scalar(

        select(func.count())

        .select_from(DataAcquisition)

        .where(
            DataAcquisition.source_id
            == context["source"].id
        )

    )

    assert count == context["baseline"]["acquisitions"]


def test_successful_acquisition_persistence(context):

    acquisition = acquire(context)

    assert acquisition.status == "succeeded"

    assert acquisition.source_code_snapshot == SOURCE_CODE

    assert acquisition.dataset_version_snapshot == "5"

    assert acquisition.started_at is not None

    assert acquisition.finished_at >= acquisition.started_at

    assert acquisition.payload_sha256 is not None

    assert len(acquisition.payload_sha256) == 64

    assert acquisition.asset_reference == (
        f"sha256/{acquisition.payload_sha256}.json"
    )

    assert context["calls"] == ["ALF"]


def test_suitability_observation_persistence(context):

    acquisition = acquire(context)

    assert acquisition.status == "succeeded"

    observation = get_observation(
        context,
        acquisition,
    )

    assert observation is not None

    assert observation.numeric_value == pytest.approx(
        43.89
    )

    assert observation.value_status == "present"

    assert observation.variable_code_snapshot == VARIABLE_CODE

    assert observation.source_variable_id == (
        context["variable"].id
    )

    assert observation.evidence_type == "derived_indicator"

    assert observation.unit == "1"

    assert observation.quality_status == "warning"

    assert observation.spatial_support == "field_aggregate"

    assert observation.valid_pixel_fraction is None

    assert observation.processing_metadata[
        "valid_area_fraction"
    ] == pytest.approx(1.0)


def test_native_asset_preservation(context):

    acquisition = acquire(context)

    assert acquisition.status == "succeeded"

    manifest = context["store"].load(
        acquisition.asset_reference
    )

    assert manifest["field_boundary_id"] == str(
        VALIDATION_BOUNDARY_ID
    )

    result = manifest["acquisition"]

    assert result["cells"][0]["class_raw"] == 4

    assert result["cells"][0]["continuous_index_raw"] == 4389

    assert result["provenance"][
        "source_generation_pinned"
    ] is True

    assert result["provenance"][
        "full_source_checksum_verified"
    ] is False


def test_historical_timestamp_preservation(context):

    acquisition = acquire(context)

    observation = get_observation(
        context,
        acquisition,
    )

    start, end = historical_interval(
        "HP0120"
    )

    assert acquisition.requested_start_at == start

    assert acquisition.requested_end_at == end

    assert observation.valid_from == start

    assert observation.valid_to == end

    assert observation.temporal_kind == "observation"

    assert observation.valid_to.astimezone(timezone.utc).year == 2020


def test_crop_scenario_preservation(context):

    acquisition = acquire(
        context,
        crop="SOY",
        management="HRLM",
        period="HP8100",
    )

    assert acquisition.status == "succeeded"

    observation = get_observation(
        context,
        acquisition,
    )

    metadata = observation.processing_metadata

    assert metadata["crop_code"] == "SOY"

    assert metadata["management"] == "rainfed_high_input"

    assert metadata["reference_period"] == "1981-2000"

    assert metadata["climate_model"] == "AgERA5"


def test_boundary_identity_preserved(context):

    acquisition = acquire(context)

    observation = get_observation(
        context,
        acquisition,
    )

    assert acquisition.field_boundary_id == (
        VALIDATION_BOUNDARY_ID
    )

    assert observation.field_boundary_id == (
        VALIDATION_BOUNDARY_ID
    )

    digest = acquisition.request_parameters[
        "geometry_sha256"
    ]

    assert len(digest) == 64

    assert observation.processing_metadata[
        "geometry_sha256"
    ] == digest


def test_legitimate_zero_suitability_preserved(context):

    set_synthetic_adapter(
        context,
        class_raw=8,
        continuous_raw=0,
    )

    acquisition = acquire(context)

    assert acquisition.status == "succeeded"

    observation = get_observation(
        context,
        acquisition,
    )

    assert observation.numeric_value == 0.0

    assert observation.value_status == "present"


def test_empty_raster_observation_withheld(context):

    set_synthetic_adapter(
        context,
        coverage=0.0,
    )

    acquisition = acquire(context)

    assert acquisition.status == "no_data"

    assert acquisition.asset_reference is not None

    observation = get_observation(
        context,
        acquisition,
    )

    assert observation.numeric_value is None

    assert observation.value_status == "missing"

    assert observation.missing_reason

    assert observation.quality_status == "poor"


def test_insufficient_coverage_withheld(context):

    set_synthetic_adapter(
        context,
        coverage=0.25,
    )

    acquisition = acquire(context)

    assert acquisition.status == "no_data"

    observation = get_observation(
        context,
        acquisition,
    )

    assert observation.numeric_value is None

    assert observation.processing_metadata[
        "valid_area_fraction"
    ] == pytest.approx(0.25)

    assert observation.processing_metadata[
        "publishable"
    ] is False


def test_coordinate_sharing_consent_required(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="consent",
    ):

        acquire(
            context,
            coordinate_sharing_confirmed=False,
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_non_boolean_consent_rejected(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="consent",
    ):

        acquire(
            context,
            coordinate_sharing_confirmed=1,
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_unauthorized_owner_rejected(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="Authorized field boundary",
    ):

        acquire(
            context,
            owner_id=uuid4(),
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_wrong_field_rejected(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="Authorized field boundary",
    ):

        acquire(
            context,
            field_id=uuid4(),
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_wrong_farm_rejected(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="Authorized field boundary",
    ):

        acquire(
            context,
            farm_id=uuid4(),
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_unknown_boundary_rejected(context):

    with pytest.raises(
        AgriculturePersistenceError,
        match="Authorized field boundary",
    ):

        acquire(
            context,
            boundary_id=uuid4(),
        )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_inactive_source_rejected(context):

    context["source"].is_enabled = False

    context["session"].flush()

    with pytest.raises(
        AgriculturePersistenceError,
        match="not enabled",
    ):

        acquire(context)

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_disabled_variable_rejected(context):

    context["variable"].is_enabled = False

    context["session"].flush()

    with pytest.raises(
        AgriculturePersistenceError,
        match="variable is disabled",
    ):

        acquire(context)

    assert context["calls"] == []

    assert_no_acquisitions_created(context)


def test_provider_failure_preserved(context):

    def failed_adapter(*args, **kwargs):

        raise RuntimeError(
            "Synthetic provider failure."
        )

    context["service"].adapter = failed_adapter

    acquisition = acquire(context)

    assert acquisition.status == "failed"

    assert acquisition.error_code == (
        "gaez_retrieval_failure"
    )

    assert acquisition.finished_at is not None

    assert acquisition.asset_reference is None

    assert get_observation(
        context,
        acquisition,
    ) is None


def test_provenance_mismatch_rejected(context):

    def mismatched_adapter(
        field,
        crop,
        period,
        management,
        coordinate_sharing_confirmed=False,
    ):

        result = make_result(
            field,
            crop,
            period,
            management,
        )

        result["provenance"]["crop_code"] = "SOY"

        return result

    context["service"].adapter = mismatched_adapter

    acquisition = acquire(context)

    assert acquisition.status == "failed"

    assert acquisition.error_code == "gaez_asset_failure"

    assert get_observation(
        context,
        acquisition,
    ) is None


def test_tampered_analysis_rejected(context):

    def tampered_adapter(
        field,
        crop,
        period,
        management,
        coordinate_sharing_confirmed=False,
    ):

        result = make_result(
            field,
            crop,
            period,
            management,
        )

        result["analysis"]["summary"][
            "weighted_index_0_100"
        ] = 99.0

        return result

    context["service"].adapter = tampered_adapter

    acquisition = acquire(context)

    assert acquisition.status == "failed"

    assert acquisition.error_code == "gaez_asset_failure"

    assert get_observation(
        context,
        acquisition,
    ) is None


def test_asset_storage_failure_preserved(
    context,
    monkeypatch,
):

    def failed_save(*args, **kwargs):

        raise OSError(
            "Synthetic asset storage failure."
        )

    monkeypatch.setattr(
        context["store"],
        "save",
        failed_save,
    )

    acquisition = acquire(context)

    assert acquisition.status == "failed"

    assert acquisition.error_code == "gaez_asset_failure"

    assert get_observation(
        context,
        acquisition,
    ) is None


def test_repeated_acquisition_preserves_history(context):

    first = acquire(context)

    second = acquire(context)

    assert first.status == "succeeded"

    assert second.status == "succeeded"

    assert first.id != second.id

    assert first.payload_sha256 == second.payload_sha256

    assert get_observation(
        context,
        first,
    ).id != get_observation(
        context,
        second,
    ).id


def test_decision_readiness_not_assumed(context):

    acquisition = acquire(context)

    observation = get_observation(
        context,
        acquisition,
    )

    assert observation.processing_metadata[
        "decision_readiness_assessed"
    ] is False

    assert "not_crop_recommendation" in (
        observation.quality_flags
    )

    assert "not_direct_field_measurement" in (
        observation.quality_flags
    )


def test_active_transaction_required(context):

    factory = get_session_factory()

    with factory() as inactive_session:

        service = AgriculturePersistenceService(
            session=inactive_session,
            asset_store=context["store"],
            adapter=context["service"].adapter,
        )

        with pytest.raises(
            AgriculturePersistenceError,
            match="active database transaction",
        ):

            service.acquire(
                **context["arguments"]
            )

    assert context["calls"] == []

    assert_no_acquisitions_created(context)
