"""Unified Farm Profile generation API tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1 import profile_generation as api

FARM_ID = uuid4()
FIELD_ID = uuid4()
BOUNDARY_ID = uuid4()
PROFILE_ID = uuid4()
OWNER_ID = uuid4()
NOW = datetime.now(timezone.utc)


def make_profile():
    return SimpleNamespace(
        id=PROFILE_ID,
        field_boundary_id=BOUNDARY_ID,
        version=2,
        status="partial",
        schema_version="unified_farm_profile_v1",
        generation_version="farm_profile_engine_v1",
        as_of=NOW,
        created_at=NOW,
        quality_summary={
            "linked_observation_count": 2663,
            "decision_readiness_assessed": False,
        },
    )


@pytest.fixture
def context(monkeypatch):
    app = FastAPI()
    app.include_router(
        api.router,
        prefix="/farms/{farm_id}/fields/{field_id}/location",
    )

    session = MagicMock()
    fields = MagicMock()
    boundaries = MagicMock()
    service = MagicMock()

    fields.get_owned.return_value = SimpleNamespace(id=FIELD_ID)

    boundaries.get_by_version.return_value = SimpleNamespace(
        id=BOUNDARY_ID,
        field_id=FIELD_ID,
        version=1,
    )

    service.create.return_value = make_profile()

    monkeypatch.setattr(api, "FieldRepository", lambda session: fields)
    monkeypatch.setattr(api, "BoundaryRepository", lambda session: boundaries)
    monkeypatch.setattr(api, "FarmProfilePersistenceService", lambda session: service)

    app.dependency_overrides[api.require_farmer] = lambda: SimpleNamespace(
        id=OWNER_ID
    )

    app.dependency_overrides[api.get_profile_write_session] = lambda: session

    endpoint = (
        f"/farms/{FARM_ID}/fields/{FIELD_ID}"
        "/location/intelligence/profiles"
    )

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            endpoint=endpoint,
            session=session,
            fields=fields,
            boundaries=boundaries,
            service=service,
        )


def create(context, body=None, version=1):
    if body is None:
        body = {"confirm_profile_generation": True}

    return context.client.post(
        context.endpoint,
        params={"boundary_version": version},
        json=body,
    )


def test_successful_profile_generation(context):
    response = create(context)
    assert response.status_code == 201
    assert response.json()["id"] == str(PROFILE_ID)
    assert response.json()["version"] == 2


def test_evidence_count_preserved(context):
    response = create(context)
    assert response.json()["linked_observation_count"] == 2663


def test_no_external_acquisition(context):
    response = create(context)
    assert response.json()["external_acquisition_performed"] is False


def test_previous_versions_preserved(context):
    response = create(context)
    assert response.json()["previous_versions_preserved"] is True


def test_explicit_confirmation_required(context):
    response = create(context, {"confirm_profile_generation": False})
    assert response.status_code == 422
    context.service.create.assert_not_called()


def test_missing_confirmation_rejected(context):
    response = create(context, {})
    assert response.status_code == 422
    context.service.create.assert_not_called()


@pytest.mark.parametrize("value", ["true", 1, "yes"])
def test_non_boolean_confirmation_rejected(context, value):
    response = create(context, {"confirm_profile_generation": value})
    assert response.status_code == 422
    context.service.create.assert_not_called()


def test_additional_request_fields_rejected(context):
    response = create(context, {
        "confirm_profile_generation": True,
        "owner_id": str(uuid4()),
    })
    assert response.status_code == 422


def test_boundary_version_required(context):
    response = context.client.post(
        context.endpoint,
        json={"confirm_profile_generation": True},
    )
    assert response.status_code == 422


def test_invalid_boundary_version_rejected(context):
    response = create(context, version=0)
    assert response.status_code == 422


def test_unauthorized_field_rejected(context):
    context.fields.get_owned.return_value = None
    response = create(context)
    assert response.status_code == 404
    context.service.create.assert_not_called()


def test_unknown_boundary_rejected(context):
    context.boundaries.get_by_version.return_value = None
    response = create(context)
    assert response.status_code == 404
    context.service.create.assert_not_called()


def test_cross_field_boundary_rejected(context):
    context.boundaries.get_by_version.return_value = SimpleNamespace(
        id=uuid4(),
        field_id=uuid4(),
    )
    response = create(context)
    assert response.status_code == 404
    context.service.create.assert_not_called()


def test_authenticated_owner_forwarded(context):
    response = create(context)
    assert response.status_code == 201

    arguments = context.service.create.call_args.kwargs

    assert arguments["owner_id"] == OWNER_ID
    assert arguments["farm_id"] == FARM_ID
    assert arguments["field_id"] == FIELD_ID
    assert arguments["boundary_version"] == 1


def test_transaction_context_completed(context):
    response = create(context)
    assert response.status_code == 201

    context.session.begin.assert_called_once()

    context.session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )


def test_fusion_failure_rejected(context):
    context.service.create.side_effect = api.ProfileFusionError(
        "Synthetic evidence failure."
    )
    response = create(context)
    assert response.status_code == 409
    assert "Synthetic evidence failure" not in response.text


def test_boundary_mismatch_rejected(context):
    profile = make_profile()
    profile.field_boundary_id = uuid4()
    context.service.create.return_value = profile
    response = create(context)
    assert response.status_code == 409


def test_decision_readiness_not_assumed(context):
    profile = make_profile()
    profile.quality_summary["decision_readiness_assessed"] = True
    context.service.create.return_value = profile
    response = create(context)
    assert response.status_code == 409


def test_database_failure_returns_safe_error(context):
    context.service.create.side_effect = OperationalError(
        "Synthetic SQL",
        {},
        RuntimeError("private database error"),
    )
    response = create(context)
    assert response.status_code == 503
    assert "private database error" not in response.text


def test_serialization_conflict_returns_409(context):
    class SerializationFailure(RuntimeError):
        sqlstate = "40001"

    context.service.create.side_effect = OperationalError(
        "Synthetic SQL",
        {},
        SerializationFailure("Concurrent test transaction."),
    )
    response = create(context)
    assert response.status_code == 409


def test_generated_profile_cache_protection(context):
    response = create(context)
    assert response.headers["cache-control"] == "no-store"


def test_generation_route_registered():
    from app.main import app

    matching = [
        operations
        for path, operations in app.openapi()["paths"].items()
        if path.endswith("/intelligence/profiles")
    ]

    assert len(matching) == 1
    assert "get" in matching[0]
    assert "post" in matching[0]

