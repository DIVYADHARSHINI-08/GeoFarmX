"""Authenticated read-only access to saved GeoDecision readiness assessments."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pydantic import BaseModel, ValidationError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.profile_intelligence import (
    get_auth_db,
    get_profile_boundary,
    no_store,
)

from app.models import (
    AnalysisRun,
    DecisionResult,
    DecisionEvidence,
    UnifiedFarmProfile,
)

from app.services.geo_decision.readiness_contract import (
    DecisionReadinessReport,
)

from app.services.geo_decision.readiness_persistence import (
    canonical_sha256,
)


router = APIRouter(
    prefix="/intelligence/decisions/readiness",
    tags=["decision-readiness"],
)


POLICY_VERSION = "decision_readiness_v1"


ReadinessStatus = Literal[
    "ready",
    "limited",
    "insufficient_data",
]

ServiceCode = Literal[
    "crop_suitability",
    "water",
    "crop_health",
    "climate",
    "risk",
]


class RunHeader(BaseModel):

    id: UUID

    profile_id: UUID

    profile_version: int

    boundary_id: UUID

    profile_cutoff: datetime

    status: str

    policy_version: str

    started_at: datetime

    finished_at: datetime


class RunPage(BaseModel):

    total: int

    limit: int

    offset: int

    items: list[RunHeader]


class CheckResponse(BaseModel):

    code: str

    status: str

    explanation: str

    observation_count: int

    context_reference_count: int

    context_reference_ids: list[UUID]


class AssessmentResponse(BaseModel):

    service_code: ServiceCode

    status: ReadinessStatus

    analysis_scope: str

    checks: list[CheckResponse]

    limitations: list[str]


class RunDetail(RunHeader):

    stored_report_sha256: str

    report_integrity_verified: bool

    decision_readiness_assessed: bool

    prediction_performed: bool

    crop_recommendations_generated: bool

    external_acquisition_performed: bool

    assessments: list[AssessmentResponse]


class ResultResponse(BaseModel):

    id: UUID

    analysis_run_id: UUID

    profile_id: UUID

    service_code: ServiceCode

    readiness_status: ReadinessStatus

    storage_status: str

    title: str

    summary: str

    confidence_level: str

    score: float | None

    rank: int | None

    evidence_count: int

    assessment: AssessmentResponse


class EvidenceResponse(BaseModel):

    id: UUID

    observation_id: UUID

    source_code: str

    variable_code: str

    evidence_role: Literal[
        "supporting",
        "limiting",
    ]

    disposition: str

    quality_status: str

    evidence_type: str

    explanation: str | None


class ResultEvidencePage(BaseModel):

    result_id: UUID

    profile_id: UUID

    total: int

    limit: int

    offset: int

    items: list[EvidenceResponse]


def not_found():

    return HTTPException(
        status_code=404,
        detail="Decision readiness resource not found.",
        headers={"Cache-Control": "no-store"},
    )


def invalid_snapshot():

    return HTTPException(
        status_code=409,
        detail="Stored decision readiness evidence requires review.",
        headers={"Cache-Control": "no-store"},
    )


def scoped_runs(boundary_id):

    return (
        select(
            AnalysisRun,
            UnifiedFarmProfile,
        )
        .join(
            UnifiedFarmProfile,
            UnifiedFarmProfile.id == AnalysisRun.profile_id,
        )
        .where(
            UnifiedFarmProfile.field_boundary_id == boundary_id,
            AnalysisRun.service_code == "decision_readiness",
            AnalysisRun.method_version == POLICY_VERSION,
            AnalysisRun.status == "succeeded",
        )
    )


def serialize_header(run, profile):

    return RunHeader(
        id=run.id,
        profile_id=profile.id,
        profile_version=profile.version,
        boundary_id=profile.field_boundary_id,
        profile_cutoff=profile.as_of,
        status=run.status,
        policy_version=run.method_version,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def find_run(session, boundary_id, run_id):

    row = session.execute(
        scoped_runs(boundary_id).where(
            AnalysisRun.id == run_id
        )
    ).one_or_none()

    if row is None:
        raise not_found()

    return row[0], row[1]


def validated_report(run, profile):

    try:

        snapshot = run.feature_snapshot

        payload = snapshot["report"]

        digest = snapshot["report_sha256"]

        if snapshot["result_type"] != "decision_readiness":
            raise ValueError("Invalid snapshot type.")

        if canonical_sha256(payload) != digest:
            raise ValueError("Report checksum mismatch.")

        report = DecisionReadinessReport.model_validate(
            payload
        )

        if report.policy_version != run.method_version:
            raise ValueError("Policy version mismatch.")

        if report.identity.field_boundary_id != profile.field_boundary_id:
            raise ValueError("Boundary mismatch.")

        if report.as_of != profile.as_of:
            raise ValueError("Profile cutoff mismatch.")

        if report.decision_readiness_assessed is not True:
            raise ValueError("Readiness assessment missing.")

        if (
            report.prediction_performed is not False
            or report.crop_recommendations_generated is not False
            or report.external_acquisition_performed is not False
        ):
            raise ValueError("Unexpected analytical claims.")

        return report, digest

    except (
        ValidationError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        raise invalid_snapshot() from None


def serialize_assessment(assessment):

    return AssessmentResponse(
        service_code=assessment.service_code,
        status=assessment.status,
        analysis_scope=assessment.analysis_scope,
        limitations=assessment.limitations,
        checks=[
            CheckResponse(
                code=item.code,
                status=item.status,
                explanation=item.explanation,
                observation_count=len(
                    item.observation_ids
                ),
                context_reference_count=len(
                    item.context_reference_ids
                ),
                context_reference_ids=(
                    item.context_reference_ids
                ),
            )
            for item in assessment.checks
        ],
    )


def expected_evidence(assessment):

    roles = {}

    for check in assessment.checks:

        role = (
            "supporting"
            if check.status == "available"
            else "limiting"
        )

        for observation_id in check.observation_ids:

            if roles.get(observation_id) != "limiting":
                roles[observation_id] = role

    return roles


def evidence_query(result):

    return select(DecisionEvidence).where(
        DecisionEvidence.decision_result_id == result.id,
        DecisionEvidence.profile_id == result.profile_id,
    )


def query_count(session, statement):

    return session.scalar(
        select(func.count()).select_from(
            statement.order_by(None).subquery()
        )
    )


def verify_result(result, run, report, digest):

    try:

        assessment = next(
            item
            for item in report.assessments
            if item.service_code == result.category
        )

        payload = result.result_payload

        status = (
            "available"
            if assessment.status == "ready"
            else "insufficient_data"
        )

        if (
            result.profile_id != run.profile_id
            or result.analysis_run_id != run.id
            or result.status != status
            or result.crop_id is not None
            or result.score is not None
            or result.score_label is not None
            or result.rank is not None
            or result.confidence_level != "unknown"
            or payload["result_type"] != "decision_readiness"
            or payload["policy_version"] != report.policy_version
            or payload["report_sha256"] != digest
            or payload["readiness"] != assessment.status
            or payload["assessment"] != assessment.model_dump(
                mode="json"
            )
            or payload["prediction_performed"] is not False
            or payload["recommendation_generated"] is not False
        ):
            raise ValueError("Decision result mismatch.")

        return assessment

    except (
        StopIteration,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        raise invalid_snapshot() from None


@router.get(
    "/runs",
    response_model=RunPage,
)
def list_readiness_runs(
    response: Response,
    profile_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    boundary_id: UUID = Depends(get_profile_boundary),
    session: Session = Depends(get_auth_db),
):

    no_store(response)

    statement = scoped_runs(boundary_id)

    if profile_id is not None:

        profile = session.scalar(
            select(UnifiedFarmProfile).where(
                UnifiedFarmProfile.id == profile_id,
                UnifiedFarmProfile.field_boundary_id == boundary_id,
            )
        )

        if profile is None:
            raise not_found()

        statement = statement.where(
            AnalysisRun.profile_id == profile_id
        )

    total = query_count(session, statement)

    rows = session.execute(
        statement.order_by(
            AnalysisRun.finished_at.desc(),
            AnalysisRun.id.desc(),
        ).limit(limit).offset(offset)
    ).all()

    return RunPage(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            serialize_header(run, profile)
            for run, profile in rows
        ],
    )


@router.get(
    "/runs/{run_id}",
    response_model=RunDetail,
)
def get_readiness_run(
    run_id: UUID,
    response: Response,
    boundary_id: UUID = Depends(get_profile_boundary),
    session: Session = Depends(get_auth_db),
):

    no_store(response)

    run, profile = find_run(
        session,
        boundary_id,
        run_id,
    )

    report, digest = validated_report(
        run,
        profile,
    )

    return RunDetail(
        **serialize_header(run, profile).model_dump(),
        stored_report_sha256=digest,
        report_integrity_verified=True,
        decision_readiness_assessed=True,
        prediction_performed=False,
        crop_recommendations_generated=False,
        external_acquisition_performed=False,
        assessments=[
            serialize_assessment(item)
            for item in report.assessments
        ],
    )


@router.get(
    "/runs/{run_id}/results",
    response_model=list[ResultResponse],
)
def get_readiness_results(
    run_id: UUID,
    response: Response,
    boundary_id: UUID = Depends(get_profile_boundary),
    session: Session = Depends(get_auth_db),
):

    no_store(response)

    run, profile = find_run(
        session,
        boundary_id,
        run_id,
    )

    report, digest = validated_report(
        run,
        profile,
    )

    rows = session.scalars(
        select(DecisionResult).where(
            DecisionResult.analysis_run_id == run.id,
            DecisionResult.profile_id == profile.id,
        ).order_by(
            DecisionResult.category
        )
    ).all()

    if (
        len(rows) != 5
        or {row.category for row in rows}
        != {item.service_code for item in report.assessments}
    ):
        raise invalid_snapshot()

    results = []

    for row in rows:

        assessment = verify_result(
            row,
            run,
            report,
            digest,
        )

        count = query_count(
            session,
            evidence_query(row),
        )

        if count != len(expected_evidence(assessment)):
            raise invalid_snapshot()

        results.append(
            ResultResponse(
                id=row.id,
                analysis_run_id=run.id,
                profile_id=profile.id,
                service_code=row.category,
                readiness_status=assessment.status,
                storage_status=row.status,
                title=row.title,
                summary=row.summary,
                confidence_level=row.confidence_level,
                score=row.score,
                rank=row.rank,
                evidence_count=count,
                assessment=serialize_assessment(
                    assessment
                ),
            )
        )

    return results


@router.get(
    "/runs/{run_id}/results/{result_id}/evidence",
    response_model=ResultEvidencePage,
)
def get_readiness_evidence(
    run_id: UUID,
    result_id: UUID,
    response: Response,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    boundary_id: UUID = Depends(get_profile_boundary),
    session: Session = Depends(get_auth_db),
):

    no_store(response)

    run, profile = find_run(
        session,
        boundary_id,
        run_id,
    )

    report, digest = validated_report(
        run,
        profile,
    )

    result = session.scalar(
        select(DecisionResult).where(
            DecisionResult.id == result_id,
            DecisionResult.analysis_run_id == run.id,
            DecisionResult.profile_id == profile.id,
        )
    )

    if result is None:
        raise not_found()

    assessment = verify_result(
        result,
        run,
        report,
        digest,
    )

    expected = expected_evidence(
        assessment
    )

    statement = evidence_query(result)

    total = query_count(
        session,
        statement,
    )

    if total != len(expected):
        raise invalid_snapshot()

    rows = session.scalars(
        statement.order_by(
            DecisionEvidence.id
        ).limit(limit).offset(offset)
    ).all()

    try:

        manifest = profile.quality_summary[
            "evidence_manifest"
        ]

        evidence_by_id = {
            UUID(str(item["observation_id"])): item
            for item in manifest
        }

        if len(evidence_by_id) != len(manifest):
            raise ValueError("Duplicate profile evidence.")

        items = []

        for row in rows:

            item = evidence_by_id[
                row.observation_id
            ]

            if (
                expected.get(row.observation_id)
                != row.evidence_role
                or item["disposition"] != "usable"
                or UUID(str(item["field_boundary_id"]))
                != boundary_id
            ):
                raise ValueError("Evidence identity mismatch.")

            items.append(
                EvidenceResponse(
                    id=row.id,
                    observation_id=row.observation_id,
                    source_code=item["source_code"],
                    variable_code=item["variable_code"],
                    evidence_role=row.evidence_role,
                    disposition=item["disposition"],
                    quality_status=item["quality_status"],
                    evidence_type=item["evidence_type"],
                    explanation=row.explanation,
                )
            )

        return ResultEvidencePage(
            result_id=result.id,
            profile_id=profile.id,
            total=total,
            limit=limit,
            offset=offset,
            items=items,
        )

    except (
        ValidationError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        raise invalid_snapshot() from None
