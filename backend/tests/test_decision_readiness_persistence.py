"""Automated tests for governed readiness persistence."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.models import (
    AnalysisRun,
    DecisionResult,
    DecisionEvidence,
    Recommendation,
)

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileContextReference,
    ProfileObservationEvidence,
    ProfileSection,
    UnifiedFarmProfileDraft,
)

from app.services.geo_decision import (
    readiness_persistence as persistence,
)

from app.services.geo_decision.readiness_engine import (
    assess_profile_readiness,
)


CUTOFF = datetime(
    2025, 12, 31,
    tzinfo=timezone.utc,
)


@pytest.fixture
def context(monkeypatch):

    owner_id = uuid4()

    identity = ProfileIdentity(
        farm_id=uuid4(),
        field_id=uuid4(),
        field_boundary_id=uuid4(),
        boundary_version=1,
        geometry_sha256="a" * 64,
        area_m2=10000,
    )

    observation = ProfileObservationEvidence(
        observation_id=uuid4(),
        field_boundary_id=identity.field_boundary_id,
        acquisition_id=uuid4(),
        source_code="fao_gaez_v5",
        variable_code="gaez_suitability_index",
        evidence_type="derived_indicator",
        temporal_kind="observation",
        spatial_support="regional",
        value_status="present",
        quality_status="warning",
        disposition="usable",
        available_at=CUTOFF - timedelta(days=1),
        valid_from=CUTOFF - timedelta(days=2),
        valid_to=CUTOFF - timedelta(days=1),
        unit="1",
    )

    sections = []

    for name in EXPECTED_SECTIONS:

        if name == "location":

            sections.append(
                ProfileSection(
                    name=name,
                    status="available",
                    context_references=[
                        ProfileContextReference(
                            reference_type="boundary_record",
                            reference_id=(
                                identity.field_boundary_id
                            ),
                        )
                    ],
                )
            )

        elif name == "agricultural":

            sections.append(
                ProfileSection(
                    name=name,
                    status="partial",
                    observations=[observation],
                    data={
                        "gaez_suitability": {
                            "scenarios": [
                                {
                                    "observation_id": str(
                                        observation.observation_id
                                    ),
                                    "crop_code": "CSV",
                                    "suitability_index": 72.58,
                                    "valid_area_fraction": 1.0,
                                    "source_generation_pinned": True,
                                    "decision_readiness_assessed": False,
                                }
                            ]
                        }
                    },
                    limitations=[
                        "Synthetic regional evidence."
                    ],
                )
            )

        else:

            sections.append(
                ProfileSection(
                    name=name,
                    status="no_data",
                    limitations=[
                        "No test evidence available."
                    ],
                )
            )

    draft = UnifiedFarmProfileDraft(
        identity=identity,
        as_of=CUTOFF,
        sections=sections,
    )

    profile = SimpleNamespace(
        id=uuid4(),
        version=1,
        field_boundary_id=identity.field_boundary_id,
        as_of=CUTOFF,
    )

    configuration = {
        "isolation": "repeatable read",
        "readonly": "off",
        "profile": profile,
    }

    session = MagicMock()

    session.in_transaction.return_value = True

    records = []

    def scalar(statement):

        sql = str(statement)

        if sql == "SHOW transaction_isolation":

            return configuration["isolation"]

        if sql == "SHOW transaction_read_only":

            return configuration["readonly"]

        if "clock_timestamp()" in sql:

            return datetime.now(timezone.utc)

        if "unified_farm_profiles" in sql:

            return configuration["profile"]

        raise AssertionError(
            f"Unexpected SQL: {sql}"
        )

    def add(record):

        if getattr(record, "id", None) is None:

            record.id = uuid4()

        records.append(record)

    def add_all(items):

        for item in items:
            add(item)

    session.scalar.side_effect = scalar

    session.add.side_effect = add

    session.add_all.side_effect = add_all

    field_repository = MagicMock()

    field_repository.get_owned.return_value = (
        SimpleNamespace(
            id=identity.field_id,
        )
    )

    boundary_repository = MagicMock()

    boundary_repository.get_by_version.return_value = (
        SimpleNamespace(
            id=identity.field_boundary_id,
        )
    )

    monkeypatch.setattr(
        persistence,
        "FieldRepository",
        MagicMock(
            return_value=field_repository,
        ),
    )

    monkeypatch.setattr(
        persistence,
        "BoundaryRepository",
        MagicMock(
            return_value=boundary_repository,
        ),
    )

    restore = MagicMock(
        return_value=draft,
    )

    monkeypatch.setattr(
        persistence,
        "restore_saved_profile",
        restore,
    )

    service = (
        persistence.DecisionReadinessPersistenceService(
            session
        )
    )

    return {
        "service": service,
        "session": session,
        "records": records,
        "configuration": configuration,
        "profile": profile,
        "draft": draft,
        "observation": observation,
        "field_repository": field_repository,
        "boundary_repository": boundary_repository,
        "restore": restore,
        "arguments": {
            "owner_id": owner_id,
            "farm_id": identity.farm_id,
            "field_id": identity.field_id,
            "boundary_version": 1,
            "profile_id": profile.id,
        },
    }


def create_run(context):

    return context["service"].create(
        **context["arguments"]
    )


def get_records(context, model):

    return [

        record

        for record in context["records"]

        if isinstance(record, model)

    ]


def assert_no_writes(context):

    assert context["records"] == []

    context["session"].add.assert_not_called()

    context["session"].add_all.assert_not_called()


def test_successful_analysis_run(context):

    run = create_run(context)

    assert isinstance(run, AnalysisRun)

    assert run.status == "succeeded"

    assert run.service_code == "decision_readiness"

    assert run.method_type == "rule_based"

    assert run.method_version == "decision_readiness_v1"


def test_analysis_profile_identity(context):

    run = create_run(context)

    assert run.profile_id == context["profile"].id

    assert run.input_parameters[
        "profile_version"
    ] == 1


def test_analysis_execution_timestamps(context):

    run = create_run(context)

    assert run.created_at <= run.started_at

    assert run.started_at <= run.finished_at


def test_five_decision_results(context):

    create_run(context)

    results = get_records(
        context,
        DecisionResult,
    )

    assert len(results) == 5

    assert {
        result.category
        for result in results
    } == {
        "crop_suitability",
        "water",
        "crop_health",
        "climate",
        "risk",
    }


def test_limited_readiness_preserved(context):

    create_run(context)

    result = next(

        item

        for item in get_records(
            context,
            DecisionResult,
        )

        if item.category == "crop_suitability"

    )

    assert result.status == "insufficient_data"

    assert result.result_payload[
        "readiness"
    ] == "limited"


def test_report_checksum_integrity(context):

    run = create_run(context)

    report = run.feature_snapshot[
        "report"
    ]

    digest = run.feature_snapshot[
        "report_sha256"
    ]

    assert persistence.canonical_sha256(
        report
    ) == digest

    for result in get_records(
        context,
        DecisionResult,
    ):

        assert result.result_payload[
            "report_sha256"
        ] == digest


def test_canonical_hash_independent_of_key_order():

    assert persistence.canonical_sha256(
        {"a": 1, "b": 2}
    ) == persistence.canonical_sha256(
        {"b": 2, "a": 1}
    )


def test_hash_detects_content_change():

    assert persistence.canonical_sha256(
        {"status": "limited"}
    ) != persistence.canonical_sha256(
        {"status": "ready"}
    )


def test_evidence_relationships_preserved(context):

    run = create_run(context)

    links = get_records(
        context,
        DecisionEvidence,
    )

    results = get_records(
        context,
        DecisionResult,
    )

    expected = next(

        result

        for result in results

        if result.category == "crop_suitability"

    )

    assert len(links) == 1

    assert links[0].decision_result_id == expected.id

    assert links[0].profile_id == run.profile_id

    assert links[0].observation_id == (
        context["observation"].observation_id
    )

    assert links[0].evidence_role == "supporting"


def test_no_scores_or_ranks_created(context):

    create_run(context)

    for result in get_records(
        context,
        DecisionResult,
    ):

        assert result.score is None

        assert result.score_label is None

        assert result.rank is None

        assert result.crop_id is None


def test_no_unsupported_confidence(context):

    create_run(context)

    for result in get_records(
        context,
        DecisionResult,
    ):

        assert result.confidence_level == "unknown"


def test_no_recommendations_created(context):

    run = create_run(context)

    assert get_records(
        context,
        Recommendation,
    ) == []

    assert run.execution_metadata[
        "recommendations_generated"
    ] is False


def test_no_external_acquisition(context):

    run = create_run(context)

    assert run.execution_metadata[
        "external_acquisition_performed"
    ] is False


def test_no_prediction_performed(context):

    run = create_run(context)

    assert run.execution_metadata[
        "prediction_performed"
    ] is False


def test_active_transaction_required(context):

    context[
        "session"
    ].in_transaction.return_value = False

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="active database transaction",
    ):

        create_run(context)

    assert_no_writes(context)


def test_repeatable_read_required(context):

    context["configuration"][
        "isolation"
    ] = "read committed"

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="repeatable read",
    ):

        create_run(context)

    assert_no_writes(context)


def test_readonly_transaction_rejected(context):

    context["configuration"][
        "readonly"
    ] = "on"

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="writable transaction",
    ):

        create_run(context)

    assert_no_writes(context)


@pytest.mark.parametrize(
    "value",
    [0, -1, True, "1", None],
)
def test_invalid_boundary_version(context, value):

    context["arguments"][
        "boundary_version"
    ] = value

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Invalid boundary version",
    ):

        create_run(context)

    assert_no_writes(context)


def test_invalid_profile_id(context):

    context["arguments"][
        "profile_id"
    ] = "not-a-uuid"

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Invalid decision input identity",
    ):

        create_run(context)

    assert_no_writes(context)


def test_unauthorized_owner_rejected(context):

    context[
        "field_repository"
    ].get_owned.return_value = None

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Accessible farm or field not found",
    ):

        create_run(context)

    context["restore"].assert_not_called()

    assert_no_writes(context)


def test_owner_identity_forwarded(context):

    create_run(context)

    arguments = context["arguments"]

    context[
        "field_repository"
    ].get_owned.assert_called_once_with(
        owner_id=arguments["owner_id"],
        farm_id=arguments["farm_id"],
        field_id=arguments["field_id"],
    )


def test_missing_boundary_rejected(context):

    context[
        "boundary_repository"
    ].get_by_version.return_value = None

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Requested field boundary not found",
    ):

        create_run(context)

    assert_no_writes(context)


def test_missing_profile_rejected(context):

    context["configuration"]["profile"] = None

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Accessible saved farm profile not found",
    ):

        create_run(context)

    assert_no_writes(context)


@pytest.mark.parametrize(
    "identity_field",
    [
        "farm_id",
        "field_id",
        "field_boundary_id",
        "boundary_version",
    ],
)
def test_profile_identity_mismatch(
    context,
    identity_field,
):

    draft = context["draft"]

    value = (
        999
        if identity_field == "boundary_version"
        else uuid4()
    )

    altered = draft.identity.model_copy(
        update={
            identity_field: value,
        }
    )

    context["restore"].return_value = (
        draft.model_copy(
            update={
                "identity": altered,
            }
        )
    )

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Saved profile identity mismatch",
    ):

        create_run(context)

    assert_no_writes(context)


def test_unknown_decision_evidence_rejected(
    context,
    monkeypatch,
):

    report = assess_profile_readiness(
        context["draft"]
    )

    report.assessments[0].checks[0].observation_ids.append(
        uuid4()
    )

    monkeypatch.setattr(
        persistence,
        "assess_profile_readiness",
        MagicMock(return_value=report),
    )

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Unknown decision observation",
    ):

        create_run(context)

    assert_no_writes(context)


def test_unknown_context_reference_rejected(
    context,
    monkeypatch,
):

    report = assess_profile_readiness(
        context["draft"]
    )

    report.assessments[0].checks[0].context_reference_ids.append(
        uuid4()
    )

    monkeypatch.setattr(
        persistence,
        "assess_profile_readiness",
        MagicMock(return_value=report),
    )

    with pytest.raises(
        persistence.DecisionReadinessPersistenceError,
        match="Unknown decision context reference",
    ):

        create_run(context)

    assert_no_writes(context)


def test_original_draft_preserved(context):

    before = context["draft"].model_dump(
        mode="json"
    )

    create_run(context)

    assert context["draft"].model_dump(
        mode="json"
    ) == before


def test_repeated_runs_preserve_history(context):

    first = create_run(context)

    second = create_run(context)

    assert first.id != second.id

    assert first.feature_snapshot[
        "report_sha256"
    ] == second.feature_snapshot[
        "report_sha256"
    ]

    assert len(
        get_records(context, AnalysisRun)
    ) == 2

    assert len(
        get_records(context, DecisionResult)
    ) == 10


def test_nested_transaction_used(context):

    create_run(context)

    context[
        "session"
    ].begin_nested.assert_called_once()


def test_persistence_failure_propagates(context):

    context["session"].flush.side_effect = (
        RuntimeError("Synthetic storage failure")
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic storage failure",
    ):

        create_run(context)

    nested = context[
        "session"
    ].begin_nested.return_value

    assert nested.__exit__.called

    assert nested.__exit__.call_args.args[0] is RuntimeError


def test_service_does_not_commit_outer_transaction(context):

    create_run(context)

    context["session"].commit.assert_not_called()

    context["session"].rollback.assert_not_called()
