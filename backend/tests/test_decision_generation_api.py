"""Regression tests for authenticated readiness generation."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from sqlalchemy.exc import OperationalError

from app.api.v1 import decision_generation as api


NOW = datetime(
    2026, 12, 19,
    tzinfo=timezone.utc,
)

SERVICES = [
    "crop_suitability",
    "water",
    "crop_health",
    "climate",
    "risk",
]


@pytest.fixture
def context(monkeypatch):

    farmer_id = uuid4()
    farm_id = uuid4()
    field_id = uuid4()
    boundary_id = uuid4()
    profile_id = uuid4()
    run_id = uuid4()

    field = SimpleNamespace(
        id=field_id
    )

    boundary = SimpleNamespace(
        id=boundary_id,
        field_id=field_id,
        version=1,
    )

    profile = SimpleNamespace(
        id=profile_id,
        field_boundary_id=boundary_id,
        version=3,
        as_of=NOW,
    )

    run = SimpleNamespace(
        id=run_id,
        profile_id=profile_id,
        service_code="decision_readiness",
        method_version="decision_readiness_v1",
        status="succeeded",
        started_at=NOW,
        finished_at=NOW,
    )

    results = [
        SimpleNamespace(
            id=uuid4(),
            profile_id=profile_id,
            analysis_run_id=run_id,
            category=code,
        )
        for code in SERVICES
    ]

    report = SimpleNamespace(
        identity=SimpleNamespace(
            farm_id=farm_id,
            field_id=field_id,
            field_boundary_id=boundary_id,
            boundary_version=1,
        ),
        assessments=[
            SimpleNamespace(
                service_code=code,
                checks=[],
            )
            for code in SERVICES
        ],
    )

    session = MagicMock()

    session.scalar.return_value = profile

    session.scalars.return_value.all.return_value = (
        results
    )

    transaction = MagicMock()

    transaction.__enter__.return_value = session

    transaction.__exit__.return_value = False

    factory = MagicMock()

    factory.begin.return_value = transaction

    field_repository = MagicMock()

    field_repository.get_owned.return_value = field

    boundary_repository = MagicMock()

    boundary_repository.get_by_version.return_value = (
        boundary
    )

    service = MagicMock()

    service.create.return_value = run

    monkeypatch.setattr(
        api,
        "get_session_factory",
        lambda: factory,
    )

    monkeypatch.setattr(
        api,
        "FieldRepository",
        lambda session: field_repository,
    )

    monkeypatch.setattr(
        api,
        "BoundaryRepository",
        lambda session: boundary_repository,
    )

    monkeypatch.setattr(
        api,
        "DecisionReadinessPersistenceService",
        lambda session: service,
    )

    monkeypatch.setattr(
        api,
        "validated_report",
        lambda run, profile: (
            report,
            "a" * 64,
        ),
    )

    monkeypatch.setattr(
        api,
        "verify_result",
        lambda result, run, report, digest: next(
            item
            for item in report.assessments
            if item.service_code == result.category
        ),
    )

    monkeypatch.setattr(
        api,
        "expected_evidence",
        lambda assessment: {
            uuid4(): "supporting"
        },
    )

    monkeypatch.setattr(
        api,
        "query_count",
        lambda session, statement: 1,
    )

    app = FastAPI()

    app.include_router(
        api.router,
        prefix=(
            "/farms/{farm_id}"
            "/fields/{field_id}"
            "/location"
        ),
    )

    app.dependency_overrides[
        api.require_farmer
    ] = lambda: SimpleNamespace(
        id=farmer_id
    )

    endpoint = (
        f"/farms/{farm_id}"
        f"/fields/{field_id}"
        "/location/intelligence"
        "/decisions/readiness/runs"
    )

    return {
        "app": app,
        "client": TestClient(app),
        "endpoint": endpoint,
        "farmer_id": farmer_id,
        "farm_id": farm_id,
        "field_id": field_id,
        "profile": profile,
        "boundary": boundary,
        "run": run,
        "report": report,
        "results": results,
        "session": session,
        "factory": factory,
        "transaction": transaction,
        "field_repository": field_repository,
        "boundary_repository": boundary_repository,
        "service": service,
    }


def request_body(context):

    return {
        "profile_id": str(context["profile"].id),
        "generation_confirmed": True,
    }


def generate(
    context,
    body=None,
    version=1,
):

    return context["client"].post(
        context["endpoint"],
        params={
            "boundary_version": version
        },
        json=(
            request_body(context)
            if body is None
            else body
        ),
    )


def test_successful_generation(context):

    response = generate(context)

    assert response.status_code == 201

    payload = response.json()

    assert payload["id"] == str(
        context["run"].id
    )

    assert payload["profile_version"] == 3

    assert payload["status"] == "succeeded"

    assert payload["decision_result_count"] == 5

    assert payload["decision_evidence_count"] == 5

    assert payload["stored_report_sha256"] == "a" * 64


def test_authenticated_owner_forwarded(context):

    response = generate(context)

    assert response.status_code == 201

    context["service"].create.assert_called_once_with(
        owner_id=context["farmer_id"],
        farm_id=context["farm_id"],
        field_id=context["field_id"],
        boundary_version=1,
        profile_id=context["profile"].id,
    )


def test_existing_runs_preserved(context):

    response = generate(context)

    assert response.status_code == 201

    assert response.json()[
        "previous_runs_preserved"
    ] is True

    context["session"].delete.assert_not_called()


def test_no_external_acquisition(context):

    response = generate(context)

    assert response.status_code == 201

    assert response.json()[
        "external_acquisition_performed"
    ] is False


def test_no_predictions_or_recommendations(context):

    response = generate(context)

    assert response.status_code == 201

    payload = response.json()

    assert payload["prediction_performed"] is False

    assert payload[
        "crop_recommendations_generated"
    ] is False

    assert payload[
        "decision_readiness_assessed"
    ] is True


@pytest.mark.parametrize(
    "confirmation",
    [
        False,
        "true",
        "yes",
        1,
        0,
        None,
    ],
)
def test_invalid_confirmation_rejected(
    context,
    confirmation,
):

    body = request_body(context)

    body["generation_confirmed"] = confirmation

    response = generate(
        context,
        body=body,
    )

    assert response.status_code == 422

    context["factory"].begin.assert_not_called()

    context["service"].create.assert_not_called()


def test_missing_confirmation_rejected(context):

    body = request_body(context)

    del body["generation_confirmed"]

    response = generate(
        context,
        body=body,
    )

    assert response.status_code == 422

    context["service"].create.assert_not_called()


def test_additional_fields_rejected(context):

    body = request_body(context)

    body["owner_id"] = str(uuid4())

    response = generate(
        context,
        body=body,
    )

    assert response.status_code == 422

    context["service"].create.assert_not_called()


def test_invalid_profile_identifier(context):

    body = request_body(context)

    body["profile_id"] = "invalid-uuid"

    response = generate(
        context,
        body=body,
    )

    assert response.status_code == 422


def test_boundary_version_required(context):

    response = context["client"].post(
        context["endpoint"],
        json=request_body(context),
    )

    assert response.status_code == 422

    context["service"].create.assert_not_called()


@pytest.mark.parametrize(
    "version",
    [0, -1],
)
def test_invalid_boundary_version(context, version):

    response = generate(
        context,
        version=version,
    )

    assert response.status_code == 422

    context["service"].create.assert_not_called()


def test_unauthenticated_request_rejected(context):

    def rejected():

        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    context["app"].dependency_overrides[
        api.require_farmer
    ] = rejected

    response = generate(context)

    assert response.status_code == 401

    context["factory"].begin.assert_not_called()


def test_unauthorized_field_rejected(context):

    context[
        "field_repository"
    ].get_owned.return_value = None

    response = generate(context)

    assert response.status_code == 404

    context["service"].create.assert_not_called()


def test_unknown_boundary_rejected(context):

    context[
        "boundary_repository"
    ].get_by_version.return_value = None

    response = generate(context)

    assert response.status_code == 404

    context["service"].create.assert_not_called()


def test_unknown_profile_rejected(context):

    context["session"].scalar.return_value = None

    response = generate(context)

    assert response.status_code == 404

    context["service"].create.assert_not_called()


def test_profile_lookup_is_boundary_scoped(context):

    response = generate(context)

    assert response.status_code == 201

    statement = context[
        "session"
    ].scalar.call_args.args[0]

    values = statement.compile().params.values()

    assert context["profile"].id in values

    assert context["boundary"].id in values


def test_repeatable_read_transaction(context):

    response = generate(context)

    assert response.status_code == 201

    statement = context[
        "session"
    ].execute.call_args.args[0]

    assert (
        "REPEATABLE READ"
        in str(statement)
    )

    context["factory"].begin.assert_called_once()


def test_transaction_context_completed(context):

    response = generate(context)

    assert response.status_code == 201

    context[
        "transaction"
    ].__exit__.assert_called_once_with(
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    "attribute",
    [
        "farm_id",
        "field_id",
        "field_boundary_id",
        "boundary_version",
    ],
)
def test_report_identity_mismatch(
    context,
    attribute,
):

    invalid = (
        2
        if attribute == "boundary_version"
        else uuid4()
    )

    setattr(
        context["report"].identity,
        attribute,
        invalid,
    )

    response = generate(context)

    assert response.status_code == 409

    assert (
        context["transaction"].__exit__.call_args.args[0]
        is HTTPException
    )


def test_incorrect_generated_profile_rejected(context):

    context["run"].profile_id = uuid4()

    response = generate(context)

    assert response.status_code == 409


def test_failed_run_rejected(context):

    context["run"].status = "failed"

    response = generate(context)

    assert response.status_code == 409


def test_incomplete_results_rejected(context):

    context[
        "session"
    ].scalars.return_value.all.return_value = (
        context["results"][:-1]
    )

    response = generate(context)

    assert response.status_code == 409

    assert (
        context["transaction"].__exit__.call_args.args[0]
        is HTTPException
    )


def test_evidence_count_mismatch(
    context,
    monkeypatch,
):

    monkeypatch.setattr(
        api,
        "query_count",
        lambda session, statement: 0,
    )

    response = generate(context)

    assert response.status_code == 409


def test_service_failure_returns_safe_response(context):

    context["service"].create.side_effect = (
        RuntimeError(
            "Private internal storage details."
        )
    )

    response = generate(context)

    assert response.status_code == 409

    assert (
        "Private internal storage details"
        not in response.text
    )

    assert (
        context["transaction"].__exit__.call_args.args[0]
        is RuntimeError
    )


@pytest.mark.parametrize(
    "code",
    [
        "40001",
        "40P01",
        "23505",
    ],
)
def test_database_conflict_returns_409(
    context,
    code,
):

    original = Exception(
        "Private database details"
    )

    original.sqlstate = code

    context["service"].create.side_effect = (
        OperationalError(
            "internal statement",
            {},
            original,
        )
    )

    response = generate(context)

    assert response.status_code == 409

    assert (
        "Private database details"
        not in response.text
    )


def test_database_failure_returns_503(context):

    context["service"].create.side_effect = (
        OperationalError(
            "internal statement",
            {},
            Exception("Internal database failure"),
        )
    )

    response = generate(context)

    assert response.status_code == 503

    assert (
        "Internal database failure"
        not in response.text
    )


def test_generation_cache_protection(context):

    response = generate(context)

    assert response.status_code == 201

    assert (
        "no-store"
        in response.headers["Cache-Control"]
    )


def test_generation_internal_metadata_hidden(context):

    response = generate(context)

    assert response.status_code == 201

    payload = response.json()

    for key in (
        "feature_snapshot",
        "input_parameters",
        "execution_metadata",
        "storage_path",
    ):

        assert key not in payload


def test_no_manual_transaction_commit(context):

    response = generate(context)

    assert response.status_code == 201

    context["session"].commit.assert_not_called()


def test_generation_route_registered():

    from app.main import app

    path = (
        "/api/v1/farms/{farm_id}/fields/{field_id}"
        "/location/intelligence/decisions/readiness/runs"
    )

    operations = app.openapi()["paths"][path]

    assert "get" in operations

    assert "post" in operations


def test_previous_read_routes_preserved():

    from app.main import app

    prefix = (
        "/api/v1/farms/{farm_id}/fields/{field_id}"
        "/location/intelligence/decisions/readiness"
    )

    paths = app.openapi()["paths"]

    expected = {
        prefix + "/runs",
        prefix + "/runs/{run_id}",
        prefix + "/runs/{run_id}/results",
        prefix + "/runs/{run_id}/results/{result_id}/evidence",
    }

    for path in expected:

        assert "get" in paths[path]
