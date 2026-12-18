"""Governance tests for the agricultural acquisition endpoint."""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import agriculture_intelligence as api


FARM_ID = uuid4()

FIELD_ID = uuid4()

BOUNDARY_ID = uuid4()

OWNER_ID = uuid4()


ENDPOINT = (
    f"/farms/{FARM_ID}/fields/{FIELD_ID}"
    "/location/intelligence/agriculture/acquisitions"
)


class FakeSession:

    def __init__(self):

        self.commits = 0

        self.rollbacks = 0

    def commit(self):

        self.commits += 1

    def rollback(self):

        self.rollbacks += 1


def make_acquisition(
    status="succeeded",
):

    now = datetime.now(
        timezone.utc
    )

    return SimpleNamespace(

        id=uuid4(),

        field_boundary_id=BOUNDARY_ID,

        source_code_snapshot="fao_gaez_v5",

        provider_snapshot="FAO / IIASA",

        dataset_version_snapshot="5",

        license_identifier_snapshot="CC-BY-4.0",

        attribution_snapshot="Synthetic test evidence.",

        status=status,

        request_parameters={

            "crop_code": "ALF",

            "reference_period": "2001-2020",

            "management": "rainfed_low_input",

            "climate_model": "AgERA5",

        },

        started_at=now,

        finished_at=now,

        payload_sha256=(
            "a" * 64
            if status == "succeeded"
            else None
        ),

        error_code=(
            None
            if status == "succeeded"
            else "gaez_retrieval_failure"
        ),

    )


@pytest.fixture
def context(monkeypatch):

    app = FastAPI()

    app.include_router(

        api.router,

        prefix=(
            "/farms/{farm_id}/fields/{field_id}"
            "/location"
        ),

    )

    session = FakeSession()

    calls = []

    class FakeService:

        def __init__(self, **kwargs):

            assert kwargs["session"] is session

        def acquire(self, **kwargs):

            calls.append(kwargs)

            return make_acquisition()

    monkeypatch.setattr(
        api,
        "AgriculturePersistenceService",
        FakeService,
    )

    app.dependency_overrides[
        api.get_authorized_boundary
    ] = lambda: BOUNDARY_ID

    app.dependency_overrides[
        api.require_farmer
    ] = lambda: SimpleNamespace(
        id=OWNER_ID
    )

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    with TestClient(app) as client:

        yield {

            "client": client,

            "session": session,

            "calls": calls,

            "app": app,

        }

    app.dependency_overrides.clear()


def valid_request():

    return {

        "crop_code": "ALF",

        "period_code": "HP0120",

        "management_code": "LRLM",

        "provider_coordinate_sharing_confirmed": True,

    }


def post(context, body):

    return context["client"].post(

        ENDPOINT,

        params={"boundary_version": 1},

        json=body,

    )


def test_successful_acquisition(context):

    response = post(
        context,
        valid_request(),
    )

    assert response.status_code == 201

    assert response.json()["status"] == "succeeded"

    assert context["session"].commits == 1

    assert context["session"].rollbacks == 0

    assert len(context["calls"]) == 1

    assert response.headers[
        "Cache-Control"
    ] == "private, no-store"


def test_authenticated_identity_forwarded(context):

    response = post(
        context,
        valid_request(),
    )

    assert response.status_code == 201

    call = context["calls"][0]

    assert call["owner_id"] == OWNER_ID

    assert call["farm_id"] == FARM_ID

    assert call["field_id"] == FIELD_ID

    assert call["boundary_id"] == BOUNDARY_ID

    assert call[
        "coordinate_sharing_confirmed"
    ] is True

    assert call["crop"] == "ALF"

    assert call["period"] == "HP0120"

    assert call["management"] == "LRLM"


@pytest.mark.parametrize(
    "consent",
    [False, 1, "true", None],
)
def test_invalid_consent_rejected(
    context,
    consent,
):

    request = valid_request()

    request[
        "provider_coordinate_sharing_confirmed"
    ] = consent

    response = post(
        context,
        request,
    )

    assert response.status_code == 422

    assert context["calls"] == []

    assert context["session"].commits == 0


def test_missing_consent_rejected(context):

    request = valid_request()

    request.pop(
        "provider_coordinate_sharing_confirmed"
    )

    assert post(
        context,
        request,
    ).status_code == 422

    assert context["calls"] == []


@pytest.mark.parametrize(
    "field,value",
    [

        ("crop_code", "RIC"),

        ("period_code", "HP8100"),

        ("management_code", "HRLM"),

    ],
)
def test_unvalidated_scenario_rejected(
    context,
    field,
    value,
):

    request = valid_request()

    request[field] = value

    assert post(
        context,
        request,
    ).status_code == 422

    assert context["calls"] == []


def test_extra_request_fields_rejected(context):

    request = valid_request()

    request["owner_id"] = str(uuid4())

    assert post(
        context,
        request,
    ).status_code == 422

    assert context["calls"] == []


def test_source_governance_failure(
    context,
    monkeypatch,
):

    class IneligibleService:

        def __init__(self, **kwargs):

            pass

        def acquire(self, **kwargs):

            raise api.AgriculturePersistenceError(
                "Synthetic private governance failure."
            )

    monkeypatch.setattr(
        api,
        "AgriculturePersistenceService",
        IneligibleService,
    )

    response = post(
        context,
        valid_request(),
    )

    assert response.status_code == 409

    assert context["session"].commits == 0

    assert context["session"].rollbacks == 1

    assert "Synthetic private" not in response.text


def test_failed_provider_acquisition_record(
    context,
    monkeypatch,
):

    class FailedService:

        def __init__(self, **kwargs):

            pass

        def acquire(self, **kwargs):

            return make_acquisition(
                status="failed",
            )

    monkeypatch.setattr(
        api,
        "AgriculturePersistenceService",
        FailedService,
    )

    response = post(
        context,
        valid_request(),
    )

    assert response.status_code == 201

    assert response.json()["status"] == "failed"

    assert response.json()["error_code"] == (
        "gaez_retrieval_failure"
    )

    assert response.json()["payload_sha256"] is None

    assert context["session"].commits == 1


def test_safe_database_failure(
    context,
    monkeypatch,
):

    from sqlalchemy.exc import SQLAlchemyError

    class BrokenService:

        def __init__(self, **kwargs):

            pass

        def acquire(self, **kwargs):

            raise SQLAlchemyError(
                "Synthetic private database failure."
            )

    monkeypatch.setattr(
        api,
        "AgriculturePersistenceService",
        BrokenService,
    )

    response = post(
        context,
        valid_request(),
    )

    assert response.status_code == 503

    assert context["session"].commits == 0

    assert context["session"].rollbacks == 1

    assert "Synthetic private" not in response.text
