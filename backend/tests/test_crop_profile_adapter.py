from datetime import date, datetime, timedelta, timezone

from types import SimpleNamespace

from unittest.mock import MagicMock

from uuid import uuid4

import pytest

from app.services.climate.climate_persistence import (
    daily_interval,
)

from app.services.geo_decision.crop_constraints import (
    CropConstraintError,
)

from app.services.geo_decision.crop_profile_adapter import (
    extract_annual_rainfall,
    assess_saved_profile_rainfall,
)


def make_context(
    count=365,
    year=2025,
):

    boundary_id = uuid4()

    acquisition_id = uuid4()

    batch_id = str(uuid4())

    geometry_hash = "a" * 64

    cutoff = datetime(
        2026, 1, 2,
        tzinfo=timezone.utc,
    )

    references = []

    rows = []

    for index in range(count):

        day = (
            date(year, 1, 1)
            + timedelta(days=index)
        )

        start, end = daily_interval(
            day,
            "Asia/Kolkata",
        )

        identifier = uuid4()

        reference = SimpleNamespace(
            observation_id=identifier,
            field_boundary_id=boundary_id,
            acquisition_id=acquisition_id,
            source_code="open_meteo_era5_daily",
            variable_code="rain_sum",
            disposition="usable",
            unit="mm",
            value_status="present",
            quality_status="warning",
            evidence_type="reanalysis",
            temporal_kind="observation",
            spatial_support="grid_cell",
            available_at=cutoff,
            valid_from=start,
            valid_to=end,
        )

        observation = SimpleNamespace(
            id=identifier,
            field_boundary_id=boundary_id,
            acquisition_id=acquisition_id,
            variable_code_snapshot="rain_sum",
            unit="mm",
            aggregation_method="daily_sum",
            data_kind="numeric",
            numeric_value=2.0,
            value_status="present",
            quality_status="warning",
            evidence_type="reanalysis",
            temporal_kind="observation",
            spatial_support="grid_cell",
            valid_from=start,
            valid_to=end,
            processing_metadata={
                "model": "era5",
                "climate_batch_id": batch_id,
                "boundary_version": 1,
                "geometry_sha256": geometry_hash,
                "local_date": day.isoformat(),
                "timezone": "Asia/Kolkata",
                "interval_semantics":
                    "start_inclusive_end_exclusive",
            },
        )

        references.append(reference)

        rows.append(observation)

    climate = SimpleNamespace(
        name="climate",
        data={
            "selected_batch_id": batch_id,
        },
        observations=references,
    )

    profile = SimpleNamespace(
        identity=SimpleNamespace(
            field_boundary_id=boundary_id,
            boundary_version=1,
            geometry_sha256=geometry_hash,
        ),
        as_of=cutoff,
        sections=[climate],
    )

    session = MagicMock()

    session.scalars.return_value.all.return_value = rows

    return SimpleNamespace(
        profile=profile,
        session=session,
        references=references,
        rows=rows,
        climate=climate,
    )


def extract(context):

    return extract_annual_rainfall(
        context.session,
        context.profile,
        2025,
    )


def test_complete_year_evidence():

    context = make_context()

    result = extract(context)

    assert len(result["observations"]) == 365

    assert len(result["observation_ids"]) == 365

    assert result["source_code"] == (
        "open_meteo_era5_daily"
    )

    assert result["timezone"] == "Asia/Kolkata"


def test_no_evidence_withheld():

    context = make_context(count=0)

    result = extract(context)

    assert result["observations"] == []

    assert result["source_code"] is None

    context.session.scalars.assert_not_called()


def test_reference_only_evidence_not_selected():

    context = make_context(count=1)

    context.references[0].disposition = (
        "reference_only"
    )

    result = extract(context)

    assert result["observations"] == []

    context.session.scalars.assert_not_called()


def test_wrong_source_not_selected():

    context = make_context(count=1)

    context.references[0].source_code = (
        "unverified_source"
    )

    result = extract(context)

    assert result["observations"] == []


def test_total_precipitation_not_substituted():

    context = make_context(count=1)

    context.references[0].variable_code = (
        "precipitation_sum"
    )

    result = extract(context)

    assert result["observations"] == []


def test_missing_database_observation_rejected():

    context = make_context(count=1)

    context.rows.clear()

    with pytest.raises(CropConstraintError):

        extract(context)


def test_duplicate_reference_rejected():

    context = make_context(count=1)

    context.references.append(
        context.references[0]
    )

    with pytest.raises(CropConstraintError):

        extract(context)


def test_cross_boundary_rejected():

    context = make_context(count=1)

    context.rows[0].field_boundary_id = uuid4()

    with pytest.raises(CropConstraintError):

        extract(context)


def test_acquisition_mismatch_rejected():

    context = make_context(count=1)

    context.rows[0].acquisition_id = uuid4()

    with pytest.raises(CropConstraintError):

        extract(context)


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("variable_code_snapshot", "precipitation_sum"),
        ("unit", "m"),
        ("aggregation_method", "daily_mean"),
        ("data_kind", "categorical"),
        ("value_status", "missing"),
        ("quality_status", "poor"),
        ("evidence_type", "field_measurement"),
        ("temporal_kind", "forecast"),
        ("spatial_support", "unknown"),
        ("numeric_value", -1),
        ("numeric_value", None),
        ("numeric_value", float("nan")),
    ],
)
def test_invalid_observation_rejected(
    attribute,
    value,
):

    context = make_context(count=1)

    setattr(
        context.rows[0],
        attribute,
        value,
    )

    with pytest.raises(CropConstraintError):

        extract(context)


@pytest.mark.parametrize(
    "key,value",
    [
        ("model", "unknown"),
        ("climate_batch_id", "wrong_batch"),
        ("boundary_version", 2),
        ("geometry_sha256", "b" * 64),
        ("local_date", "invalid"),
        ("local_date", "2025-01-02"),
        ("interval_semantics", "unknown"),
    ],
)
def test_invalid_processing_metadata(
    key,
    value,
):

    context = make_context(count=1)

    context.rows[0].processing_metadata[
        key
    ] = value

    with pytest.raises(CropConstraintError):

        extract(context)


def test_missing_batch_identity_rejected():

    context = make_context(count=1)

    context.climate.data[
        "selected_batch_id"
    ] = None

    with pytest.raises(CropConstraintError):

        extract(context)


def test_future_evidence_rejected():

    context = make_context(count=1)

    context.references[0].available_at = (
        context.profile.as_of
        + timedelta(days=1)
    )

    with pytest.raises(CropConstraintError):

        extract(context)


def test_interval_mismatch_rejected():

    context = make_context(count=1)

    context.rows[0].valid_to = (
        context.rows[0].valid_to
        + timedelta(hours=1)
    )

    with pytest.raises(CropConstraintError):

        extract(context)


def test_mixed_acquisition_rejected():

    context = make_context(count=2)

    another_acquisition = uuid4()

    context.references[1].acquisition_id = (
        another_acquisition
    )

    context.rows[1].acquisition_id = (
        another_acquisition
    )

    with pytest.raises(CropConstraintError):

        extract(context)


def test_duplicate_calendar_day_rejected():

    context = make_context(count=2)

    context.rows[1].processing_metadata[
        "local_date"
    ] = "2025-01-01"

    context.rows[1].valid_from = (
        context.rows[0].valid_from
    )

    context.rows[1].valid_to = (
        context.rows[0].valid_to
    )

    context.references[1].valid_from = (
        context.rows[0].valid_from
    )

    context.references[1].valid_to = (
        context.rows[0].valid_to
    )

    with pytest.raises(CropConstraintError):

        extract(context)


def test_zero_daily_rainfall_preserved():

    context = make_context(count=1)

    context.rows[0].numeric_value = 0

    result = extract(context)

    assert result["observations"][0].value_mm == 0


def test_report_provenance(monkeypatch):

    context = make_context()

    stored = SimpleNamespace(
        id=uuid4(),
        version=3,
    )

    monkeypatch.setattr(
        "app.services.geo_decision.crop_profile_adapter."
        "restore_saved_profile",
        lambda session, profile: context.profile,
    )

    report = assess_saved_profile_rainfall(
        context.session,
        stored,
        "csv",
        2025,
    )

    assert report["profile_id"] == str(stored.id)

    assert report["profile_version"] == 3

    assert report["annual_evidence"][
        "annual_rainfall_mm"
    ] == 730

    assert report["evidence_provenance"][
        "observation_count"
    ] == 365

    assert report["status"] == (
        "within_absolute_range"
    )

    assert report["suitability_score"] is None

    assert report["recommendation_generated"] is False

    assert report["external_acquisition_performed"] is False


def test_partial_year_report_withheld(monkeypatch):

    context = make_context(count=364)

    stored = SimpleNamespace(
        id=uuid4(),
        version=3,
    )

    monkeypatch.setattr(
        "app.services.geo_decision.crop_profile_adapter."
        "restore_saved_profile",
        lambda session, profile: context.profile,
    )

    report = assess_saved_profile_rainfall(
        context.session,
        stored,
        "soy",
        2025,
    )

    assert report["status"] == "insufficient_data"

    assert report["annual_evidence"][
        "annual_rainfall_mm"
    ] is None

    assert report["annual_evidence"][
        "valid_days"
    ] == 364


def test_adapter_is_read_only():

    context = make_context(count=1)

    extract(context)

    for operation in (
        "add",
        "add_all",
        "delete",
        "commit",
        "flush",
    ):

        getattr(
            context.session,
            operation,
        ).assert_not_called()
