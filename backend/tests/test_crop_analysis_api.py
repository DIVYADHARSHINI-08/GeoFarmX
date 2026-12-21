from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import crop_analysis_intelligence as api

from app.services.geo_decision.crop_analysis_persistence import (
    calculate_report_sha256,
    collect_evidence_roles,
)


@pytest.fixture
def context():

    profile_id = uuid4()
    boundary_id = uuid4()
    run_id = uuid4()
    result_id = uuid4()
    crop_id = uuid4()

    observation_id = uuid4()
    acquisition_id = uuid4()

    timestamp = datetime(
        2026, 1, 2,
        tzinfo=timezone.utc,
    )

    profile = SimpleNamespace(
        id=profile_id,
        version=3,
        field_boundary_id=boundary_id,
        as_of=timestamp,
    )

    report = {
        "analysis_version": "crop_analysis_v1",

        "profile_id": str(profile_id),

        "profile_version": 3,

        "field_boundary_id": str(boundary_id),

        "boundary_version": 1,

        "profile_cutoff": timestamp.isoformat(),

        "crop_id": str(crop_id),

        "crop_code": "csv",

        "gaez_crop_code": "CSV",

        "common_name": "Cassava",

        "assessment_year": 2025,

        "analysis_status": "partial",

        "overall_suitability": "not_assessed",

        "suitability_score": None,

        "rank": None,

        "prediction_performed": False,

        "recommendation_generated": False,

        "actual_crop_inferred": False,

        "external_acquisition_performed": False,

        "regional_context": {
            "scenarios": [{
                "observation_id": str(observation_id),
                "acquisition_id": str(acquisition_id),
                "suitability_index": 93.39,
                "payload_sha256": "a" * 64,
            }]
        },

        "constraints": {
            "annual_rainfall": {
                "status": "insufficient_data",

                "annual_evidence": {
                    "valid_days": 0,
                    "annual_rainfall_mm": None,
                },

                "evidence_provenance": {
                    "observation_ids": [],
                    "observation_count": 0,
                    "acquisition_id": None,
                    "source_code": None,
                },
            }
        },
    }

    digest = calculate_report_sha256(report)

    run = SimpleNamespace(
        id=run_id,

        profile_id=profile_id,

        service_code=api.SERVICE_CODE,

        status="succeeded",

        method_version="crop_analysis_v1",

        started_at=timestamp,

        finished_at=timestamp,

        input_parameters={
            "crop_code": "csv",
            "assessment_year": 2025,
            "boundary_version": 1,
        },

        execution_metadata={
            "result_type": api.SERVICE_CODE,
            "report_sha256": digest,
            "analysis_status": "partial",
            "decision_result_id": str(result_id),
            "evidence_count": 1,
        },
    )

    decision = SimpleNamespace(
        id=result_id,

        profile_id=profile_id,

        analysis_run_id=run_id,

        crop_id=crop_id,

        result_code="crop_reference_csv",

        category="crop_suitability",

        status="insufficient_data",

        confidence_level="unknown",

        score=None,
        score_label=None,
        rank=None,

        result_payload={
            "result_type": api.SERVICE_CODE,
            "report_sha256": digest,
            "report": report,
        },

        explanation_details={
            "linked_observation_count": 1,
        },
    )

    role, explanation = collect_evidence_roles(
        report
    )[observation_id]

    link = SimpleNamespace(
        id=uuid4(),
        observation_id=observation_id,
        profile_id=profile_id,
        evidence_role=role,
        explanation=explanation,
    )

    observation = SimpleNamespace(
        id=observation_id,

        variable_code_snapshot="gaez_suitability_index",

        value_status="present",

        quality_status="warning",

        evidence_type="derived_indicator",

        numeric_value=93.39,

        unit="1",

        valid_from=timestamp,

        valid_to=timestamp,
    )

    acquisition = SimpleNamespace(
        id=acquisition_id,
        source_code_snapshot="fao_gaez_v5",
        payload_sha256="a" * 64,
    )

    run_rows = [(run, profile)]

    evidence_rows = [
        (link, observation, acquisition)
    ]

    decision_rows = [decision]

    session = MagicMock()

    def execute(statement):

        result = MagicMock()

        if "decision_evidence" in str(statement):

            result.all.return_value = evidence_rows

        else:

            result.all.return_value = run_rows

            result.one_or_none.return_value = (
                run_rows[0]
                if run_rows else None
            )

        return result

    session.execute.side_effect = execute

    session.scalars.return_value.all.return_value = (
        decision_rows
    )

    session.scalar.return_value = 1

    app = FastAPI()

    app.include_router(
        api.router,
        prefix="/farms/{farm_id}/fields/{field_id}/location",
    )

    app.dependency_overrides[
        api.get_profile_boundary
    ] = lambda: boundary_id

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    farm_id = uuid4()
    field_id = uuid4()

    base = (
        f"/farms/{farm_id}/fields/{field_id}/location"
        "/intelligence/decisions/crop-analysis/runs"
    )

    return SimpleNamespace(
        app=app,
        client=TestClient(app),
        base=base,
        url=f"{base}/{run_id}",
        session=session,
        profile=profile,
        run=run,
        decision=decision,
        report=report,
        observation=observation,
        acquisition=acquisition,
        link=link,
        run_rows=run_rows,
        decision_rows=decision_rows,
        evidence_rows=evidence_rows,
        boundary_id=boundary_id,
    )


def refresh_digest(context):

    digest = calculate_report_sha256(
        context.report
    )

    context.decision.result_payload[
        "report_sha256"
    ] = digest

    context.run.execution_metadata[
        "report_sha256"
    ] = digest


def test_history(context):

    response = context.client.get(
        context.base
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1

    assert len(payload["items"]) == 1

    assert payload["items"][0]["crop_code"] == "csv"

    assert payload["items"][0]["analysis_status"] == (
        "partial"
    )


def test_saved_report(context):

    response = context.client.get(
        context.url
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["report"] == context.report

    assert payload["overall_suitability"] == (
        "not_assessed"
    )

    assert payload["recommendation_generated"] is False


def test_report_checksum_tampering(context):

    context.report["common_name"] = "Tampered"

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_result_score_rejected(context):

    context.decision.score = 0.95

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_result_rank_rejected(context):

    context.decision.rank = 1

    response = context.client.get(context.url)

    assert response.status_code == 409


@pytest.mark.parametrize(
    "field",
    [
        "prediction_performed",
        "recommendation_generated",
        "actual_crop_inferred",
        "external_acquisition_performed",
    ],
)
def test_unsupported_claim(context, field):

    context.report[field] = True

    refresh_digest(context)

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_profile_mismatch(context):

    context.report["profile_id"] = str(uuid4())

    refresh_digest(context)

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_boundary_mismatch(context):

    context.report["field_boundary_id"] = str(uuid4())

    refresh_digest(context)

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_crop_identity_mismatch(context):

    context.report["crop_id"] = str(uuid4())

    refresh_digest(context)

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_wrong_assessment_year(context):

    context.report["assessment_year"] = 2024

    refresh_digest(context)

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_missing_result_rejected(context):

    context.decision_rows.clear()

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_unknown_run(context):

    context.run_rows.clear()

    response = context.client.get(context.url)

    assert response.status_code == 404


def test_evidence_retrieval(context):

    response = context.client.get(
        context.url + "/evidence"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1

    assert len(payload["items"]) == 1

    item = payload["items"][0]

    assert item["source_code"] == "fao_gaez_v5"

    assert item["variable_code"] == "gaez_suitability_index"

    assert item["evidence_role"] == "contextual"

    assert item["value"] == 93.39


def test_evidence_pagination(context):

    response = context.client.get(
        context.url + "/evidence",
        params={
            "limit": 1,
            "offset": 1,
        },
    )

    assert response.status_code == 200

    assert response.json()["total"] == 1

    assert response.json()["items"] == []


def test_missing_evidence_rejected(context):

    context.evidence_rows.clear()

    response = context.client.get(
        context.url + "/evidence"
    )

    assert response.status_code == 409


def test_evidence_role_tampering(context):

    context.link.evidence_role = "supporting"

    response = context.client.get(
        context.url + "/evidence"
    )

    assert response.status_code == 409


def test_evidence_source_tampering(context):

    context.acquisition.source_code_snapshot = (
        "unknown_source"
    )

    response = context.client.get(
        context.url + "/evidence"
    )

    assert response.status_code == 409


def test_evidence_value_tampering(context):

    context.observation.numeric_value = 100

    response = context.client.get(context.url)

    assert response.status_code == 409


def test_wrong_source_checksum(context):

    context.acquisition.payload_sha256 = "b" * 64

    response = context.client.get(context.url)

    assert response.status_code == 409


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_invalid_history_pagination(context, params):

    response = context.client.get(
        context.base,
        params=params,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_invalid_evidence_pagination(context, params):

    response = context.client.get(
        context.url + "/evidence",
        params=params,
    )

    assert response.status_code == 422


@pytest.mark.parametrize("status", [401, 404])
def test_authorization_rejection(context, status):

    def reject():

        raise HTTPException(
            status_code=status,
            detail="Access denied",
        )

    context.app.dependency_overrides[
        api.get_profile_boundary
    ] = reject

    response = context.client.get(context.url)

    assert response.status_code == status


def test_private_cache_protection(context):

    for url in (
        context.base,
        context.url,
        context.url + "/evidence",
    ):

        response = context.client.get(url)

        assert response.status_code == 200

        assert "no-store" in response.headers[
            "cache-control"
        ]


def test_service_and_boundary_query_scope(context):

    statement = api.scoped_runs(
        context.boundary_id
    )

    parameters = statement.compile().params

    assert context.boundary_id in parameters.values()

    assert api.SERVICE_CODE in parameters.values()


def test_internal_execution_metadata_not_exposed(context):

    response = context.client.get(context.url)

    assert response.status_code == 200

    payload = response.json()

    for key in (
        "feature_snapshot",
        "execution_metadata",
        "input_parameters",
        "storage_path",
    ):

        assert key not in payload


def test_read_only_routes(context):

    schema = context.app.openapi()

    assert len(schema["paths"]) == 3

    for operations in schema["paths"].values():

        assert set(operations) == {"get"}


def test_read_only_database_operations(context):

    for url in (
        context.base,
        context.url,
        context.url + "/evidence",
    ):

        assert context.client.get(url).status_code == 200

    for operation in (
        "add",
        "add_all",
        "delete",
        "flush",
        "commit",
    ):

        getattr(
            context.session,
            operation,
        ).assert_not_called()
