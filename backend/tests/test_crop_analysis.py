import json

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.services.geo_decision import crop_analysis

from app.services.geo_decision.crop_constraints import (
    DailyRainfall,
    CropConstraintError,
)


@pytest.fixture
def context(monkeypatch):

    boundary = uuid4()
    observation_id = uuid4()
    acquisition_id = uuid4()

    cutoff = datetime(
        2026, 1, 2,
        tzinfo=timezone.utc,
    )

    reference = SimpleNamespace(
        observation_id=observation_id,
        acquisition_id=acquisition_id,
        field_boundary_id=boundary,
        source_code="fao_gaez_v5",
        variable_code="gaez_suitability_index",
        disposition="usable",
        quality_status="warning",
        available_at=cutoff,
    )

    observation = SimpleNamespace(
        id=observation_id,
        field_boundary_id=boundary,
        acquisition_id=acquisition_id,
        value_status="present",
        quality_status="warning",
        numeric_value=93.39,
        processing_metadata={
            "valid_area_fraction": 1.0,
        },
    )

    acquisition = SimpleNamespace(
        id=acquisition_id,
        payload_sha256="a" * 64,
        attribution_snapshot="FAO / IIASA",
        license_identifier_snapshot="CC-BY-4.0",
    )

    key = (
        "5",
        "CSV",
        "2001-2020",
        "rainfed_low_input",
        "AgERA5",
        "historical",
    )

    scenario = {
        "observation_id": str(observation_id),
        "acquisition_id": str(acquisition_id),
        "source_code": "fao_gaez_v5",
        "dataset_version": key[0],
        "crop_code": key[1],
        "reference_period": key[2],
        "management": key[3],
        "climate_model": key[4],
        "scenario": key[5],
        "suitability_index": 93.39,
        "valid_area_fraction": 1.0,
        "payload_sha256": "a" * 64,
        "source_generation_pinned": True,
        "decision_readiness_assessed": False,
    }

    agriculture = SimpleNamespace(
        name="agricultural",
        data={
            "gaez_suitability": {
                "scenarios": [scenario],
            }
        },
        observations=[reference],
    )

    soil = SimpleNamespace(
        name="soil",
        data={},
        observations=[],
    )

    climate = SimpleNamespace(
        name="climate",
        data={},
        observations=[],
    )

    profile = SimpleNamespace(
        identity=SimpleNamespace(
            field_boundary_id=boundary,
            boundary_version=1,
        ),
        as_of=cutoff,
        sections=[agriculture, soil, climate],
    )

    stored = SimpleNamespace(
        id=uuid4(),
        version=3,
    )

    catalogue = SimpleNamespace(
        id=uuid4(),
        common_name="Cassava",
    )

    session = MagicMock()

    session.scalar.return_value = catalogue

    records = {
        observation_id: observation,
        acquisition_id: acquisition,
    }

    session.get.side_effect = (
        lambda model, identifier:
            records.get(identifier)
    )

    rainfall = [
        DailyRainfall(
            date(2025, 1, 1)
            + timedelta(days=index),
            975.6 if index == 0 else 0,
        )
        for index in range(365)
    ]

    evidence = {
        "observations": rainfall,
        "observation_ids": [
            str(uuid4())
            for _ in rainfall
        ],
        "acquisition_id": str(uuid4()),
        "source_code": "open_meteo_era5_daily",
        "timezone": "Asia/Kolkata",
    }

    monkeypatch.setattr(
        crop_analysis,
        "restore_saved_profile",
        lambda session, stored: profile,
    )

    monkeypatch.setattr(
        crop_analysis,
        "extract_annual_rainfall",
        lambda session, profile, year: evidence,
    )

    monkeypatch.setattr(
        crop_analysis,
        "validated_scenario",
        lambda item, identity: key,
    )

    return SimpleNamespace(
        session=session,
        profile=profile,
        stored=stored,
        scenario=scenario,
        reference=reference,
        observation=observation,
        acquisition=acquisition,
        agriculture=agriculture,
        soil=soil,
        climate=climate,
        catalogue=catalogue,
        evidence=evidence,
        records=records,
    )


def analyze(context):

    return crop_analysis.analyze_saved_crop(
        context.session,
        context.stored,
        "csv",
        2025,
    )


def regional(context, code="CSV"):

    return crop_analysis.extract_regional_context(
        context.session,
        context.profile,
        code,
    )


def test_consolidated_report(context):

    result = analyze(context)

    assert result["analysis_status"] == "partial"
    assert result["crop_code"] == "csv"

    assert result["regional_context"][
        "scenarios"
    ][0]["suitability_index"] == 93.39

    assert result["constraints"][
        "annual_rainfall"
    ]["status"] == "within_absolute_range"

    assert result["constraints"][
        "annual_rainfall"
    ]["annual_evidence"][
        "annual_rainfall_mm"
    ] == 975.6

    assert result["evaluated_constraint_count"] == 1


def test_no_unsupported_claims(context):

    result = analyze(context)

    assert result["suitability_score"] is None
    assert result["rank"] is None

    assert result["overall_suitability"] == (
        "not_assessed"
    )

    for key in (
        "actual_crop_inferred",
        "prediction_performed",
        "recommendation_generated",
        "external_acquisition_performed",
    ):

        assert result[key] is False


def test_profile_and_crop_identity(context):

    result = analyze(context)

    assert result["profile_id"] == str(
        context.stored.id
    )

    assert result["profile_version"] == 3

    assert result["crop_id"] == str(
        context.catalogue.id
    )


def test_missing_crop_rejected(context):

    context.session.scalar.return_value = None

    with pytest.raises(CropConstraintError):

        analyze(context)


def test_crop_name_mismatch_rejected(context):

    context.catalogue.common_name = "Wrong crop"

    with pytest.raises(CropConstraintError):

        analyze(context)


def test_missing_regional_observation(context):

    context.records.pop(
        context.observation.id
    )

    with pytest.raises(CropConstraintError):

        regional(context)


def test_cross_boundary_rejected(context):

    context.observation.field_boundary_id = uuid4()

    with pytest.raises(CropConstraintError):

        regional(context)


def test_acquisition_mismatch_rejected(context):

    context.observation.acquisition_id = uuid4()

    with pytest.raises(CropConstraintError):

        regional(context)


@pytest.mark.parametrize(
    "key,value",
    [
        ("crop_code", "SOY"),
        ("dataset_version", "4"),
        ("reference_period", "1981-2000"),
        ("management", "irrigated_high_input"),
        ("climate_model", "invalid"),
        ("scenario", "future"),
        ("suitability_index", 95),
        ("suitability_index", True),
        ("suitability_index", -1),
        ("payload_sha256", "b" * 64),
        ("source_code", "unknown"),
        ("source_generation_pinned", False),
        ("decision_readiness_assessed", True),
        ("valid_area_fraction", 0.5),
        ("valid_area_fraction", True),
    ],
)
def test_tampered_regional_scenario(
    context,
    key,
    value,
):

    context.scenario[key] = value

    with pytest.raises(CropConstraintError):

        regional(context)


def test_other_crop_still_validated(context):

    context.scenario["suitability_index"] = 100

    with pytest.raises(CropConstraintError):

        regional(context, code="SOY")


def test_duplicate_reference_rejected(context):

    context.agriculture.data[
        "gaez_suitability"
    ]["scenarios"].append(
        context.scenario
    )

    with pytest.raises(CropConstraintError):

        regional(context)


def test_reference_only_rejected(context):

    context.reference.disposition = (
        "reference_only"
    )

    with pytest.raises(CropConstraintError):

        regional(context)


def test_no_matching_crop_context(context):

    result = regional(context, code="SOY")

    assert result["status"] == "insufficient_data"
    assert result["scenarios"] == []


def test_temperature_and_soil_withheld(context):

    result = analyze(context)

    for variable in (
        "temperature",
        "soil_ph",
    ):

        constraint = result["constraints"][variable]

        assert constraint["status"] == (
            "insufficient_data"
        )

        assert constraint["evaluated_value"] is None

        assert constraint[
            "comparison_evidence_ids"
        ] == []


def test_temperature_not_automatically_evaluated(context):

    context.climate.observations.append(
        SimpleNamespace(
            variable_code="temperature_2m_mean",
            disposition="usable",
            value_status="present",
            quality_status="warning",
        )
    )

    result = analyze(context)

    temperature = result["constraints"][
        "temperature"
    ]

    assert temperature["status"] == "not_evaluated"

    assert temperature["evaluated_value"] is None


def test_no_environmental_evidence(context):

    context.agriculture.observations.clear()

    context.agriculture.data[
        "gaez_suitability"
    ]["scenarios"].clear()

    context.evidence["observations"] = []
    context.evidence["observation_ids"] = []
    context.evidence["source_code"] = None
    context.evidence["acquisition_id"] = None

    result = analyze(context)

    assert result["analysis_status"] == (
        "insufficient_data"
    )

    assert result["evaluated_constraint_count"] == 0


def test_report_deterministic_and_serializable(context):

    first = analyze(context)
    second = analyze(context)

    assert first == second

    json.dumps(first, allow_nan=False)


def test_analysis_is_read_only(context):

    analyze(context)

    for operation in (
        "add",
        "add_all",
        "flush",
        "commit",
        "delete",
    ):

        getattr(
            context.session,
            operation,
        ).assert_not_called()
