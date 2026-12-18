from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services.farm_profile.evidence_selection import (
    EvidenceSelectionError,
    FarmProfileEvidenceRepository,
    classify_evidence,
)


NOW = datetime(
    2026, 12, 18, 17, 0,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()


def make_records():

    source_id = uuid4()

    variable_id = uuid4()

    acquisition_id = uuid4()

    source = SimpleNamespace(
        id=source_id,
        code="soilgrids_global",
        is_enabled=True,
        access_status="available",
        license_status="permitted",
        license_identifier="CC BY 4.0",
        license_checked_at=NOW - timedelta(days=2),
    )

    variable = SimpleNamespace(
        id=variable_id,
        source_id=source_id,
        code="phh2o",
        data_kind="numeric",
        evidence_type="model_prediction",
        native_unit="pH x 10",
        canonical_unit="pH",
        is_enabled=True,
    )

    acquisition = SimpleNamespace(
        id=acquisition_id,
        source_id=source_id,
        field_boundary_id=BOUNDARY_ID,
        source_code_snapshot=source.code,
        license_identifier_snapshot="CC BY 4.0",
        attribution_snapshot="Synthetic evidence",
        finished_at=NOW - timedelta(days=1),
        status="succeeded",
    )

    observation = SimpleNamespace(
        id=uuid4(),
        field_boundary_id=BOUNDARY_ID,
        acquisition_id=acquisition_id,
        source_id=source_id,
        source_variable_id=variable_id,
        variable_code_snapshot="phh2o",
        data_kind="numeric",
        numeric_value=6.7,
        text_value=None,
        unit="pH",
        value_status="present",
        quality_status="warning",
        evidence_type="model_prediction",
        temporal_kind="static",
        spatial_support="grid_cell",
        created_at=NOW - timedelta(days=1),
        valid_from=None,
        valid_to=None,
        issued_at=None,
    )

    return (
        observation,
        acquisition,
        source,
        variable,
    )


def screen(records):

    return classify_evidence(
        *records,
        as_of=NOW,
    )


def test_eligible_soil_observation():

    result = screen(make_records())

    assert result.section == "soil"

    assert (
        result.reference.disposition
        == "usable"
    )


def test_reference_preserves_observation_identity():

    records = make_records()

    result = screen(records)

    assert result.reference.observation_id == records[0].id


def test_disabled_source_excluded():

    records = make_records()

    records[2].is_enabled = False

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_unverified_licence_excluded():

    records = make_records()

    records[2].license_status = "unknown"

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_licence_snapshot_mismatch_excluded():

    records = make_records()

    records[1].license_identifier_snapshot = (
        "Different licence"
    )

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_disabled_variable_excluded():

    records = make_records()

    records[3].is_enabled = False

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_missing_value_preserved():

    records = make_records()

    records[0].numeric_value = None

    records[0].value_status = "missing"

    records[0].quality_status = "poor"

    assert (
        screen(records).reference.disposition
        == "missing"
    )


def test_zero_value_preserved():

    records = make_records()

    records[0].numeric_value = 0.0

    assert (
        screen(records).reference.disposition
        == "usable"
    )


def test_nonfinite_value_excluded():

    records = make_records()

    records[0].numeric_value = float("nan")

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_unit_mismatch_excluded():

    records = make_records()

    records[0].unit = "invalid"

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_unknown_quality_reference_only():

    records = make_records()

    records[0].quality_status = "unknown"

    assert (
        screen(records).reference.disposition
        == "reference_only"
    )


def test_poor_quality_reference_only():

    records = make_records()

    records[0].quality_status = "poor"

    assert (
        screen(records).reference.disposition
        == "reference_only"
    )


def test_expired_forecast_reference_only():

    records = make_records()

    records[2].code = "open_meteo_forecast"

    records[1].source_code_snapshot = (
        "open_meteo_forecast"
    )

    records[0].temporal_kind = "forecast"

    records[0].valid_from = (
        NOW - timedelta(hours=3)
    )

    records[0].valid_to = (
        NOW - timedelta(hours=2)
    )

    result = screen(records)

    assert result.section == "weather"

    assert (
        result.reference.disposition
        == "reference_only"
    )

    assert "expired" in result.reference.reason


def test_forecast_unknown_issue_time_reference_only():

    records = make_records()

    records[0].temporal_kind = "forecast"

    records[0].valid_from = NOW

    records[0].valid_to = (
        NOW + timedelta(hours=2)
    )

    assert (
        screen(records).reference.disposition
        == "reference_only"
    )


def test_future_acquisition_not_selected():

    records = make_records()

    records[1].finished_at = (
        NOW + timedelta(hours=1)
    )

    assert screen(records) is None


def test_future_observation_not_selected():

    records = make_records()

    records[0].temporal_kind = "observation"

    records[0].valid_from = NOW

    records[0].valid_to = (
        NOW + timedelta(hours=1)
    )

    assert screen(records) is None


def test_cross_boundary_acquisition_rejected():

    records = make_records()

    records[1].field_boundary_id = uuid4()

    with pytest.raises(EvidenceSelectionError):

        screen(records)


def test_cross_source_observation_rejected():

    records = make_records()

    records[0].source_id = uuid4()

    with pytest.raises(EvidenceSelectionError):

        screen(records)


def test_variable_identity_mismatch_excluded():

    records = make_records()

    records[0].variable_code_snapshot = (
        "another_variable"
    )

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_failed_acquisition_excluded():

    records = make_records()

    records[1].status = "failed"

    assert (
        screen(records).reference.disposition
        == "excluded"
    )


def test_repository_collects_read_only_evidence():

    session = MagicMock()

    session.in_transaction.return_value = True

    session.execute.return_value.all.return_value = [
        make_records()
    ]

    repository = FarmProfileEvidenceRepository(
        session
    )

    result = repository.collect(
        boundary_id=BOUNDARY_ID,
        as_of=NOW,
    )

    assert len(result) == 1

    session.add.assert_not_called()

    session.add_all.assert_not_called()

    session.commit.assert_not_called()


def test_repository_rejects_duplicate_evidence():

    session = MagicMock()

    session.in_transaction.return_value = True

    records = make_records()

    session.execute.return_value.all.return_value = [
        records,
        records,
    ]

    repository = FarmProfileEvidenceRepository(
        session
    )

    with pytest.raises(EvidenceSelectionError):

        repository.collect(
            boundary_id=BOUNDARY_ID,
            as_of=NOW,
        )


def test_repository_requires_transaction():

    session = MagicMock()

    session.in_transaction.return_value = False

    repository = FarmProfileEvidenceRepository(
        session
    )

    with pytest.raises(EvidenceSelectionError):

        repository.collect(
            boundary_id=BOUNDARY_ID,
            as_of=NOW,
        )
