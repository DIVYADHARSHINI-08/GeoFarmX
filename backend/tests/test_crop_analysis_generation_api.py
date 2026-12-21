"""Generation route tests reusing actual read-side integrity verification."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app.api.v1 import crop_analysis_generation as api
from test_crop_analysis_api import context, refresh_digest


@pytest.fixture
def generation(context, monkeypatch):
    context.farmer_id = uuid4()
    parts = context.base.split("/")
    context.farm_id = UUID(parts[2])
    context.field_id = UUID(parts[4])

    context.app.include_router(
        api.router, prefix="/farms/{farm_id}/fields/{field_id}/location"
    )
    context.app.dependency_overrides[api.require_farmer] = (
        lambda: SimpleNamespace(id=context.farmer_id)
    )

    context.session.scalar.return_value = context.profile
    context.transaction = MagicMock()
    context.transaction.__enter__.return_value = context.session
    context.transaction.__exit__.return_value = False
    context.factory = MagicMock()
    context.factory.begin.return_value = context.transaction

    context.fields = MagicMock()
    context.fields.get_owned.return_value = SimpleNamespace(id=context.field_id)
    context.boundaries = MagicMock()
    context.boundaries.get_by_version.return_value = SimpleNamespace(
        id=context.boundary_id, field_id=context.field_id, version=1
    )
    context.service = MagicMock()
    context.service.create.return_value = context.run

    monkeypatch.setattr(api, "get_session_factory", lambda: context.factory)
    monkeypatch.setattr(api, "FieldRepository", lambda session: context.fields)
    monkeypatch.setattr(api, "BoundaryRepository", lambda session: context.boundaries)
    monkeypatch.setattr(api, "CropAnalysisPersistenceService", lambda session: context.service)
    return context


def body(g):
    return {
        "profile_id": str(g.profile.id),
        "crop_code": "csv",
        "assessment_year": 2025,
        "generation_confirmed": True,
    }


def post(g, payload=None, version=1):
    return g.client.post(
        g.base,
        params={} if version is None else {"boundary_version": version},
        json=body(g) if payload is None else payload,
    )


def test_generation_success(generation):
    g = generation
    response = post(g)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["id"] == str(g.run.id)
    assert data["result_id"] == str(g.decision.id)
    assert data["report_sha256"] == g.run.execution_metadata["report_sha256"]
    assert data["evidence_count"] == 1
    assert data["analysis_status"] == "partial"
    assert data["overall_suitability"] == "not_assessed"
    assert data["previous_runs_preserved"] is True
    for flag in ("actual_crop_inferred", "external_acquisition_performed",
                 "prediction_performed", "recommendation_generated"):
        assert data[flag] is False
    for key in ("feature_snapshot", "input_parameters", "execution_metadata",
                "storage_path", "report"):
        assert key not in data
    assert "no-store" in response.headers["Cache-Control"]
    g.service.create.assert_called_once_with(
        owner_id=g.farmer_id, farm_id=g.farm_id, field_id=g.field_id,
        boundary_version=1, profile_id=g.profile.id, crop_code="csv", year=2025,
    )
    g.fields.get_owned.assert_called_once_with(
        owner_id=g.farmer_id, farm_id=g.farm_id, field_id=g.field_id,
    )
    g.boundaries.get_by_version.assert_called_once_with(g.field_id, 1)
    assert "REPEATABLE READ" in str(g.session.execute.call_args_list[0].args[0])
    g.transaction.__exit__.assert_called_once_with(None, None, None)
    g.session.commit.assert_not_called()
    g.session.delete.assert_not_called()
    values = list(g.session.scalar.call_args.args[0].compile().params.values())
    assert g.profile.id in values and g.boundary_id in values


@pytest.mark.parametrize("key,value", [
    ("generation_confirmed", False), ("generation_confirmed", "true"),
    ("generation_confirmed", 1), ("generation_confirmed", None),
    ("crop_code", "rice"), ("crop_code", "CSV"), ("crop_code", None),
    ("assessment_year", True), ("assessment_year", "2025"),
    ("assessment_year", 2025.5), ("assessment_year", 0),
    ("assessment_year", 9999), ("profile_id", "invalid"),
    ("owner_id", "untrusted"),
])
def test_strict_request(generation, key, value):
    payload = body(generation)
    payload[key] = value
    assert post(generation, payload).status_code == 422
    generation.factory.begin.assert_not_called()
    generation.service.create.assert_not_called()


@pytest.mark.parametrize("key", ["profile_id", "crop_code", "assessment_year", "generation_confirmed"])
def test_required_fields(generation, key):
    payload = body(generation)
    del payload[key]
    assert post(generation, payload).status_code == 422
    generation.service.create.assert_not_called()


@pytest.mark.parametrize("version", [None, 0, -1, "invalid"])
def test_boundary_version(generation, version):
    assert post(generation, version=version).status_code == 422
    generation.factory.begin.assert_not_called()


def test_future_year(generation):
    payload = body(generation)
    payload["assessment_year"] = 2027
    assert post(generation, payload).status_code == 422
    generation.service.create.assert_not_called()


def test_authentication(generation):
    def rejected():
        raise HTTPException(401, "Authentication required")
    generation.app.dependency_overrides[api.require_farmer] = rejected
    assert post(generation).status_code == 401
    generation.factory.begin.assert_not_called()


@pytest.mark.parametrize("target", ["field", "boundary", "profile"])
def test_unknown_or_unowned_scope(generation, target):
    g = generation
    if target == "field":
        g.fields.get_owned.return_value = None
    elif target == "boundary":
        g.boundaries.get_by_version.return_value = None
    else:
        g.session.scalar.return_value = None
    assert post(g).status_code == 404
    g.service.create.assert_not_called()


@pytest.mark.parametrize("attr,value", [
    ("profile_id", uuid4()), ("service_code", "decision_readiness"),
    ("status", "failed"),
])
def test_run_identity(generation, attr, value):
    setattr(generation.run, attr, value)
    assert post(generation).status_code == 409
    assert generation.transaction.__exit__.call_args.args[0] is HTTPException


def test_wrong_requested_crop(generation):
    payload = body(generation)
    payload["crop_code"] = "soy"
    assert post(generation, payload).status_code == 409


def test_wrong_requested_year(generation):
    payload = body(generation)
    payload["assessment_year"] = 2024
    assert post(generation, payload).status_code == 409


def test_checksum_mismatch_rolls_back(generation):
    generation.report["common_name"] = "Tampered"
    assert post(generation).status_code == 409
    assert generation.transaction.__exit__.call_args.args[0] is HTTPException


def test_no_result_rolls_back(generation):
    generation.decision_rows.clear()
    assert post(generation).status_code == 409


def test_evidence_mismatch_rolls_back(generation):
    generation.evidence_rows.clear()
    assert post(generation).status_code == 409
    assert generation.transaction.__exit__.call_args.args[0] is HTTPException


def test_evidence_provenance(generation):
    generation.acquisition.payload_sha256 = "b" * 64
    assert post(generation).status_code == 409


def test_score_protection(generation):
    generation.decision.score = 0.9
    assert post(generation).status_code == 409


@pytest.mark.parametrize("flag", [
    "prediction_performed", "recommendation_generated",
    "actual_crop_inferred", "external_acquisition_performed",
])
def test_unsupported_claim(generation, flag):
    generation.report[flag] = True
    refresh_digest(generation)
    assert post(generation).status_code == 409


def test_zero_evidence_success(generation):
    g = generation
    g.report["regional_context"]["scenarios"] = []
    g.report["analysis_status"] = "insufficient_data"
    g.run.execution_metadata["analysis_status"] = "insufficient_data"
    g.run.execution_metadata["evidence_count"] = 0
    g.decision.explanation_details["linked_observation_count"] = 0
    g.evidence_rows.clear()
    refresh_digest(g)
    response = post(g)
    assert response.status_code == 201, response.text
    assert response.json()["analysis_status"] == "insufficient_data"
    assert response.json()["evidence_count"] == 0


def test_failed_service_rolls_back(generation):
    generation.service.create.side_effect = ValueError("private internal detail")
    response = post(generation)
    assert response.status_code == 409
    assert "private internal detail" not in response.text
    assert generation.transaction.__exit__.call_args.args[0] is ValueError


@pytest.mark.parametrize("code,expected", [
    ("40001", 409), ("40P01", 409), ("23505", 409), ("08006", 503),
])
def test_database_errors(generation, code, expected):
    original = Exception("private db detail")
    original.sqlstate = code
    generation.service.create.side_effect = OperationalError("private query", {}, original)
    response = post(generation)
    assert response.status_code == expected
    assert "private db detail" not in response.text


def test_commit_failure_not_reported_as_success(generation):
    generation.transaction.__exit__.side_effect = OperationalError(
        "private query", {}, Exception("private failure")
    )
    assert post(generation).status_code == 503


def test_router_registration():
    from app.main import app
    base = (
        "/api/v1/farms/{farm_id}/fields/{field_id}/location"
        "/intelligence/decisions/crop-analysis/runs"
    )
    paths = app.openapi()["paths"]
    assert set(paths[base]) == {"get", "post"}
    assert set(paths[base + "/{run_id}"]) == {"get"}
    assert set(paths[base + "/{run_id}/evidence"]) == {"get"}
