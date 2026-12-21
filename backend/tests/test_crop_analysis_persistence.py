from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.models.analysis_run import AnalysisRun
from app.models.decision_result import DecisionResult
from app.models.decision_evidence import DecisionEvidence

from app.services.geo_decision import (
    crop_analysis_persistence as persistence,
)


@pytest.fixture
def context(monkeypatch):

    session = MagicMock()

    session.in_transaction.return_value = True

    session.new = set()
    session.dirty = set()
    session.deleted = set()

    owner_id = uuid4()
    farm_id = uuid4()
    field_id = uuid4()
    profile_id = uuid4()
    boundary_id = uuid4()
    crop_id = uuid4()

    regional_id = uuid4()

    rainfall_ids = [
        uuid4(),
        uuid4(),
    ]

    profile = SimpleNamespace(
        id=profile_id,
        version=3,
        field_boundary_id=boundary_id,
    )

    session.scalar.return_value = profile

    isolation = MagicMock()

    isolation.scalar_one.return_value = (
        "repeatable read"
    )

    writable = MagicMock()

    writable.scalar_one.return_value = "off"

    session.execute.side_effect = [
        isolation,
        writable,
    ]

    report = {
        "analysis_version": "crop_analysis_v1",

        "requirements_version": "ecocrop_reference_v1",

        "profile_id": str(profile_id),

        "profile_version": 3,

        "field_boundary_id": str(boundary_id),

        "boundary_version": 1,

        "crop_id": str(crop_id),

        "crop_code": "csv",

        "common_name": "Cassava",

        "assessment_year": 2025,

        "analysis_status": "partial",

        "overall_suitability": "not_assessed",

        "suitability_score": None,

        "rank": None,

        "actual_crop_inferred": False,

        "prediction_performed": False,

        "recommendation_generated": False,

        "external_acquisition_performed": False,

        "evaluated_constraint_count": 1,

        "limitations": [
            "Partial reference assessment."
        ],

        "regional_context": {
            "scenarios": [
                {
                    "observation_id": str(regional_id),
                }
            ]
        },

        "constraints": {
            "annual_rainfall": {
                "status": "within_absolute_range",

                "annual_evidence": {
                    "valid_days": 2,
                },

                "evidence_provenance": {
                    "observation_ids": [
                        str(identifier)
                        for identifier in rainfall_ids
                    ],

                    "observation_count": 2,
                },
            }
        },
    }

    monkeypatch.setattr(
        persistence,
        "analyze_saved_crop",
        lambda session, profile, crop_code, year:
            report,
    )

    all_evidence = [
        regional_id,
        *rainfall_ids,
    ]

    session.scalars.return_value.all.return_value = (
        all_evidence
    )

    added = []

    def add_record(record):

        record.id = uuid4()

        if isinstance(record, AnalysisRun):

            record.created_at = datetime.now(
                timezone.utc
            )

        added.append(record)

    session.add.side_effect = add_record

    arguments = {
        "owner_id": owner_id,

        "farm_id": farm_id,

        "field_id": field_id,

        "boundary_version": 1,

        "profile_id": profile_id,

        "crop_code": "csv",

        "year": 2025,
    }

    return SimpleNamespace(
        session=session,

        service=persistence.CropAnalysisPersistenceService(
            session
        ),

        arguments=arguments,

        report=report,

        added=added,

        isolation=isolation,

        writable=writable,

        evidence_ids=all_evidence,
    )


def create(context):

    return context.service.create(
        **context.arguments
    )


def test_analysis_run_persistence(context):

    run = create(context)

    assert run.status == "succeeded"

    assert run.service_code == (
        "crop_reference_analysis"
    )

    assert run.method_type == "rule_based"

    assert run.finished_at >= run.started_at

    assert run.started_at >= run.created_at


def test_decision_result_persistence(context):

    run = create(context)

    result = next(
        item
        for item in context.added
        if isinstance(item, DecisionResult)
    )

    assert result.analysis_run_id == run.id

    assert result.profile_id == run.profile_id

    assert result.category == "crop_suitability"

    assert result.status == "insufficient_data"

    assert result.score is None
    assert result.rank is None
    assert result.score_label is None

    assert result.confidence_level == "unknown"

    assert result.result_payload["report"] == (
        context.report
    )


def test_report_hash_integrity(context):

    run = create(context)

    expected = persistence.calculate_report_sha256(
        context.report
    )

    assert run.execution_metadata[
        "report_sha256"
    ] == expected

    result = next(
        item
        for item in context.added
        if isinstance(item, DecisionResult)
    )

    assert result.result_payload[
        "report_sha256"
    ] == expected


def test_evidence_relationships(context):

    run = create(context)

    links = context.session.add_all.call_args.args[0]

    assert len(links) == 3

    assert all(
        isinstance(item, DecisionEvidence)
        for item in links
    )

    assert {
        item.observation_id
        for item in links
    } == set(context.evidence_ids)

    assert all(
        item.profile_id == run.profile_id
        for item in links
    )

    assert sum(
        item.evidence_role == "contextual"
        for item in links
    ) == 1

    assert sum(
        item.evidence_role == "supporting"
        for item in links
    ) == 2


def test_incomplete_rainfall_evidence_role(context):

    context.report["constraints"][
        "annual_rainfall"
    ]["status"] = "insufficient_data"

    roles = persistence.collect_evidence_roles(
        context.report
    )

    assert sum(
        item[0] == "limiting"
        for item in roles.values()
    ) == 2


def test_active_transaction_required(context):

    context.session.in_transaction.return_value = False

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="active database transaction",
    ):

        create(context)

    context.session.add.assert_not_called()


def test_repeatable_read_required(context):

    context.isolation.scalar_one.return_value = (
        "read committed"
    )

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Repeatable-read",
    ):

        create(context)

    context.session.add.assert_not_called()


def test_read_only_transaction_rejected(context):

    context.writable.scalar_one.return_value = "on"

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="writable transaction",
    ):

        create(context)

    context.session.add.assert_not_called()


def test_unrelated_changes_rejected(context):

    context.session.new = {object()}

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Pending unrelated",
    ):

        create(context)

    context.session.add.assert_not_called()


def test_unavailable_owned_profile_rejected(context):

    context.session.scalar.return_value = None

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Owned saved farm profile",
    ):

        create(context)

    context.session.add.assert_not_called()


@pytest.mark.parametrize(
    "version",
    [0, -1, True, "1"],
)
def test_invalid_boundary_version(context, version):

    context.arguments["boundary_version"] = version

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Invalid boundary version",
    ):

        create(context)

    context.session.add.assert_not_called()


@pytest.mark.parametrize(
    "key,value",
    [
        ("profile_id", str(uuid4())),
        ("profile_version", 99),
        ("field_boundary_id", str(uuid4())),
        ("boundary_version", 2),
        ("crop_code", "soy"),
        ("assessment_year", 2024),
    ],
)
def test_report_identity_mismatch(
    context, key, value
):

    context.report[key] = value

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="report identity mismatch",
    ):

        create(context)

    context.session.add_all.assert_not_called()


@pytest.mark.parametrize(
    "key,value",
    [
        ("overall_suitability", "suitable"),
        ("suitability_score", 0.9),
        ("rank", 1),
        ("prediction_performed", True),
        ("recommendation_generated", True),
        ("actual_crop_inferred", True),
        ("external_acquisition_performed", True),
    ],
)
def test_unsupported_claim_rejected(
    context, key, value
):

    context.report[key] = value

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Unsupported analytical claim",
    ):

        create(context)

    context.session.add_all.assert_not_called()


def test_invalid_analysis_status(context):

    context.report["analysis_status"] = "complete"

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Unexpected crop analytical status",
    ):

        create(context)


def test_unlinked_evidence_rejected(context):

    context.session.scalars.return_value.all.return_value = []

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="not linked",
    ):

        create(context)

    context.session.add_all.assert_not_called()


def test_duplicate_evidence_rejected(context):

    identifiers = context.report["constraints"][
        "annual_rainfall"
    ]["evidence_provenance"]["observation_ids"]

    identifiers[1] = identifiers[0]

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Duplicate analytical evidence",
    ):

        create(context)


def test_evidence_count_mismatch(context):

    context.report["constraints"][
        "annual_rainfall"
    ]["evidence_provenance"]["observation_count"] = 999

    with pytest.raises(
        persistence.CropAnalysisPersistenceError,
        match="Annual rainfall evidence count mismatch",
    ):

        create(context)


def test_hash_detects_report_change(context):

    first = persistence.calculate_report_sha256(
        context.report
    )

    context.report["common_name"] = "Changed"

    second = persistence.calculate_report_sha256(
        context.report
    )

    assert first != second


def test_service_does_not_commit(context):

    create(context)

    context.session.commit.assert_not_called()

    context.session.rollback.assert_not_called()

    context.session.begin_nested.assert_called_once()


def test_failed_analysis_uses_savepoint(context):

    context.report["rank"] = 1

    with pytest.raises(
        persistence.CropAnalysisPersistenceError
    ):

        create(context)

    manager = context.session.begin_nested.return_value

    assert manager.__exit__.call_args.args[0] is (
        persistence.CropAnalysisPersistenceError
    )

    context.session.commit.assert_not_called()
