"""Regression tests for the GeoDecision read-only API."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import decision_readiness as api


NOW = datetime(
    2026, 12, 19,
    tzinfo=timezone.utc,
)

PREFIX = "/intelligence/decisions/readiness"

STATUSES = {
    "crop_suitability": "limited",
    "water": "limited",
    "crop_health": "limited",
    "climate": "ready",
    "risk": "insufficient_data",
}


@pytest.fixture
def context(monkeypatch):

    boundary_id = uuid4()

    profile_id = uuid4()

    observation_id = uuid4()

    run_id = uuid4()

    profile = SimpleNamespace(
        id=profile_id,
        version=3,
        field_boundary_id=boundary_id,
        as_of=NOW,
        quality_summary={
            "evidence_manifest": [
                {
                    "observation_id": str(observation_id),
                    "field_boundary_id": str(boundary_id),
                    "source_code": "fao_gaez_v5",
                    "variable_code": "suitability_index",
                    "disposition": "usable",
                    "quality_status": "warning",
                    "evidence_type": "model_estimate",
                }
            ]
        },
    )

    assessments = []

    for service, status in STATUSES.items():

        check = SimpleNamespace(
            code="evidence_check",
            status="available",
            explanation="Existing evidence is available.",
            observation_ids=[observation_id],
            context_reference_ids=[],
        )

        serialized = {
            "service_code": service,
            "status": status,
            "analysis_scope": "Readiness assessment only.",
            "limitations": [
                "Not a crop recommendation."
            ],
            "checks": [
                {
                    "code": check.code,
                    "status": check.status,
                    "explanation": check.explanation,
                    "observation_ids": [
                        str(observation_id)
                    ],
                    "context_reference_ids": [],
                }
            ],
        }

        assessment = SimpleNamespace(
            service_code=service,
            status=status,
            analysis_scope=serialized["analysis_scope"],
            limitations=serialized["limitations"],
            checks=[check],
            model_dump=lambda data=serialized, **kwargs: data,
        )

        assessments.append(assessment)

    report = SimpleNamespace(
        policy_version="decision_readiness_v1",
        identity=SimpleNamespace(
            field_boundary_id=boundary_id
        ),
        as_of=NOW,
        decision_readiness_assessed=True,
        prediction_performed=False,
        crop_recommendations_generated=False,
        external_acquisition_performed=False,
        assessments=assessments,
    )

    raw_report = {
        "policy_version": report.policy_version,
        "assessments": [
            item.model_dump(mode="json")
            for item in assessments
        ],
    }

    digest = api.canonical_sha256(raw_report)

    run = SimpleNamespace(
        id=run_id,
        profile_id=profile_id,
        status="succeeded",
        service_code="decision_readiness",
        method_version="decision_readiness_v1",
        started_at=NOW,
        finished_at=NOW,
        feature_snapshot={
            "result_type": "decision_readiness",
            "report": raw_report,
            "report_sha256": digest,
        },
    )

    results = []

    for assessment in assessments:

        result = SimpleNamespace(
            id=uuid4(),
            analysis_run_id=run_id,
            profile_id=profile_id,
            category=assessment.service_code,
            status=(
                "available"
                if assessment.status == "ready"
                else "insufficient_data"
            ),
            title="Evidence readiness",
            summary="Assessment completed.",
            crop_id=None,
            score=None,
            score_label=None,
            rank=None,
            confidence_level="unknown",
            result_payload={
                "result_type": "decision_readiness",
                "policy_version": report.policy_version,
                "report_sha256": digest,
                "readiness": assessment.status,
                "assessment": assessment.model_dump(
                    mode="json"
                ),
                "prediction_performed": False,
                "recommendation_generated": False,
            },
        )

        results.append(result)

    selected = results[0]

    evidence = SimpleNamespace(
        id=uuid4(),
        decision_result_id=selected.id,
        profile_id=profile_id,
        observation_id=observation_id,
        evidence_role="supporting",
        explanation="Evidence supports readiness.",
    )

    session = MagicMock()

    session.execute.return_value.one_or_none.return_value = (
        run,
        profile,
    )

    session.execute.return_value.all.return_value = [
        (run, profile)
    ]

    session.scalars.return_value.all.return_value = (
        results
    )

    session.scalar.return_value = selected

    monkeypatch.setattr(
        api,
        "DecisionReadinessReport",
        SimpleNamespace(
            model_validate=lambda payload: report
        ),
    )

    monkeypatch.setattr(
        api,
        "query_count",
        lambda session, statement: 1,
    )

    app = FastAPI()

    app.include_router(api.router)

    app.dependency_overrides[
        api.get_profile_boundary
    ] = lambda: boundary_id

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    client = TestClient(app)

    return {
        "app": app,
        "client": client,
        "session": session,
        "boundary_id": boundary_id,
        "profile": profile,
        "run": run,
        "report": report,
        "results": results,
        "selected": selected,
        "evidence": evidence,
    }


def run_url(context):

    return (
        f"{PREFIX}/runs/"
        f"{context['run'].id}"
    )


def evidence_url(context):

    return (
        run_url(context)
        + f"/results/{context['selected'].id}/evidence"
    )


def prepare_evidence(context):

    context[
        "session"
    ].scalars.return_value.all.return_value = [
        context["evidence"]
    ]


def test_run_history(context):

    response = context["client"].get(
        f"{PREFIX}/runs"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1

    assert len(payload["items"]) == 1

    assert payload["items"][0]["id"] == str(
        context["run"].id
    )

    assert payload["items"][0]["profile_version"] == 3


def test_history_boundary_scope(context):

    context["client"].get(
        f"{PREFIX}/runs"
    )

    statement = context[
        "session"
    ].execute.call_args.args[0]

    params = statement.compile().params

    assert context["boundary_id"] in params.values()

    assert "decision_readiness" in params.values()

    assert "decision_readiness_v1" in params.values()


def test_empty_history(context, monkeypatch):

    context[
        "session"
    ].execute.return_value.all.return_value = []

    monkeypatch.setattr(
        api,
        "query_count",
        lambda session, statement: 0,
    )

    response = context["client"].get(
        f"{PREFIX}/runs"
    )

    assert response.status_code == 200

    assert response.json()["items"] == []

    assert response.json()["total"] == 0


def test_profile_filtered_history(context):

    context["session"].scalar.return_value = (
        context["profile"]
    )

    response = context["client"].get(
        f"{PREFIX}/runs",
        params={
            "profile_id": str(context["profile"].id)
        },
    )

    assert response.status_code == 200

    statement = context[
        "session"
    ].execute.call_args.args[0]

    assert (
        context["profile"].id
        in statement.compile().params.values()
    )


def test_unknown_profile_filter(context):

    context["session"].scalar.return_value = None

    response = context["client"].get(
        f"{PREFIX}/runs",
        params={"profile_id": str(uuid4())},
    )

    assert response.status_code == 404


def test_readiness_detail(context):

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["report_integrity_verified"] is True

    assert payload["decision_readiness_assessed"] is True

    assert len(payload["assessments"]) == 5

    assert {
        item["service_code"]: item["status"]
        for item in payload["assessments"]
    } == STATUSES


def test_unsupported_claims_remain_false(context):

    payload = context["client"].get(
        run_url(context)
    ).json()

    assert payload["prediction_performed"] is False

    assert payload[
        "crop_recommendations_generated"
    ] is False

    assert payload[
        "external_acquisition_performed"
    ] is False


def test_checksum_tampering_rejected(context):

    context[
        "run"
    ].feature_snapshot["report_sha256"] = "0" * 64

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 409


def test_report_boundary_mismatch(context):

    context[
        "report"
    ].identity.field_boundary_id = uuid4()

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 409


def test_report_cutoff_mismatch(context):

    context["report"].as_of = datetime(
        2025, 1, 1,
        tzinfo=timezone.utc,
    )

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "flag",
    [
        "prediction_performed",
        "crop_recommendations_generated",
        "external_acquisition_performed",
    ],
)
def test_unexpected_analytical_claim_rejected(
    context,
    flag,
):

    setattr(
        context["report"],
        flag,
        True,
    )

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "suffix",
    [
        "",
        "/results",
        "/results/" + str(uuid4()) + "/evidence",
    ],
)
def test_unknown_run_rejected(context, suffix):

    context[
        "session"
    ].execute.return_value.one_or_none.return_value = None

    response = context["client"].get(
        f"{PREFIX}/runs/{uuid4()}{suffix}"
    )

    assert response.status_code == 404


def test_run_query_is_boundary_scoped(context):

    context["client"].get(
        run_url(context)
    )

    statement = context[
        "session"
    ].execute.call_args.args[0]

    values = statement.compile().params.values()

    assert context["boundary_id"] in values

    assert context["run"].id in values


def test_five_service_results(context):

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 200

    results = response.json()

    assert len(results) == 5

    assert {
        item["service_code"]: item["readiness_status"]
        for item in results
    } == STATUSES

    for item in results:

        assert item["score"] is None

        assert item["rank"] is None

        assert item["confidence_level"] == "unknown"


def test_incomplete_result_collection_rejected(context):

    context[
        "session"
    ].scalars.return_value.all.return_value = (
        context["results"][:-1]
    )

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 409


def test_unsupported_score_rejected(context):

    context["results"][0].score = 0.95

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 409


def test_result_assessment_tampering_rejected(context):

    context[
        "results"
    ][0].result_payload["readiness"] = "ready"

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 409


def test_result_cross_profile_mismatch(context):

    context["results"][0].profile_id = uuid4()

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 409


def test_result_evidence_count_mismatch(
    context,
    monkeypatch,
):

    monkeypatch.setattr(
        api,
        "query_count",
        lambda session, statement: 2,
    )

    response = context["client"].get(
        run_url(context) + "/results"
    )

    assert response.status_code == 409


def test_evidence_page(context):

    prepare_evidence(context)

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1

    assert len(payload["items"]) == 1

    item = payload["items"][0]

    assert item["observation_id"] == str(
        context["evidence"].observation_id
    )

    assert item["source_code"] == "fao_gaez_v5"

    assert item["disposition"] == "usable"

    assert item["evidence_role"] == "supporting"


def test_evidence_pagination(context):

    prepare_evidence(context)

    response = context["client"].get(
        evidence_url(context),
        params={"limit": 1, "offset": 0},
    )

    assert response.status_code == 200

    assert response.json()["limit"] == 1

    assert response.json()["offset"] == 0


def test_evidence_role_tampering(context):

    prepare_evidence(context)

    context["evidence"].evidence_role = "limiting"

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 409


def test_reference_only_evidence_rejected(context):

    prepare_evidence(context)

    context[
        "profile"
    ].quality_summary["evidence_manifest"][0][
        "disposition"
    ] = "reference_only"

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 409


def test_unknown_observation_rejected(context):

    prepare_evidence(context)

    context["evidence"].observation_id = uuid4()

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 409


def test_cross_boundary_evidence_rejected(context):

    prepare_evidence(context)

    context[
        "profile"
    ].quality_summary["evidence_manifest"][0][
        "field_boundary_id"
    ] = str(uuid4())

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 409


def test_unknown_result_rejected(context):

    context["session"].scalar.return_value = None

    response = context["client"].get(
        evidence_url(context)
    )

    assert response.status_code == 404


def test_result_lookup_is_run_and_profile_scoped(context):

    prepare_evidence(context)

    context["client"].get(
        evidence_url(context)
    )

    statement = context[
        "session"
    ].scalar.call_args.args[0]

    values = statement.compile().params.values()

    assert context["run"].id in values

    assert context["profile"].id in values

    assert context["selected"].id in values


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_history_pagination_validation(
    context,
    params,
):

    response = context["client"].get(
        f"{PREFIX}/runs",
        params=params,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
    ],
)
def test_evidence_pagination_validation(
    context,
    params,
):

    response = context["client"].get(
        evidence_url(context),
        params=params,
    )

    assert response.status_code == 422


def test_invalid_run_uuid(context):

    response = context["client"].get(
        f"{PREFIX}/runs/not-a-uuid"
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "status_code",
    [401, 404],
)
def test_authorization_dependency_rejection(
    context,
    status_code,
):

    def rejected():

        raise HTTPException(
            status_code=status_code,
            detail="Access denied.",
        )

    context["app"].dependency_overrides[
        api.get_profile_boundary
    ] = rejected

    response = context["client"].get(
        f"{PREFIX}/runs"
    )

    assert response.status_code == status_code

    context["session"].execute.assert_not_called()


def test_private_cache_protection(context):

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 200

    assert "no-store" in response.headers[
        "Cache-Control"
    ]


def test_internal_metadata_not_exposed(context):

    response = context["client"].get(
        run_url(context)
    )

    assert response.status_code == 200

    payload = response.json()

    for key in (
        "feature_snapshot",
        "execution_metadata",
        "input_parameters",
        "geometry_sha256",
        "storage_path",
    ):
        assert key not in payload

    assert "stored_report_sha256" in payload


def test_read_only_operation(context):

    context["client"].get(
        run_url(context)
    )

    context["client"].get(
        run_url(context) + "/results"
    )

    session = context["session"]

    session.add.assert_not_called()

    session.add_all.assert_not_called()

    session.delete.assert_not_called()

    session.commit.assert_not_called()

    session.flush.assert_not_called()


def test_read_only_routes_registered(context):

    paths = context["app"].openapi()["paths"]

    assert len(paths) == 4

    for operations in paths.values():

        assert set(operations) == {"get"}
