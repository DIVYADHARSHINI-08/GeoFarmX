"""Authenticated, read-only crop analytical reports."""

from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.v1.profile_intelligence import (
    get_profile_boundary,
    get_auth_db,
    no_store,
)

from app.models.analysis_run import AnalysisRun
from app.models.decision_result import DecisionResult
from app.models.decision_evidence import DecisionEvidence
from app.models.environmental_observation import EnvironmentalObservation
from app.models.data_acquisition import DataAcquisition
from app.models.profile_observation import ProfileObservation
from app.models.unified_farm_profile import UnifiedFarmProfile

from app.services.geo_decision.crop_analysis_persistence import (
    SERVICE_CODE,
    calculate_report_sha256,
    collect_evidence_roles,
)


router = APIRouter(
    prefix="/intelligence/decisions/crop-analysis",
    tags=["Crop Analytical Intelligence"],
)


def not_found():

    raise HTTPException(
        status_code=404,
        detail="Crop analysis not found.",
        headers={"Cache-Control": "no-store"},
    )


def invalid_snapshot():

    raise HTTPException(
        status_code=409,
        detail="Stored crop analytical integrity verification failed.",
        headers={"Cache-Control": "no-store"},
    )


def require(condition):

    if not condition:

        invalid_snapshot()


def scoped_runs(boundary_id):

    return (
        select(
            AnalysisRun,
            UnifiedFarmProfile,
        )
        .join(
            UnifiedFarmProfile,
            AnalysisRun.profile_id == UnifiedFarmProfile.id,
        )
        .where(
            AnalysisRun.service_code == SERVICE_CODE,
            AnalysisRun.status == "succeeded",
            UnifiedFarmProfile.field_boundary_id == boundary_id,
        )
    )


def find_run(session, boundary_id, run_id):

    row = session.execute(
        scoped_runs(boundary_id).where(
            AnalysisRun.id == run_id
        )
    ).one_or_none()

    if row is None:

        not_found()

    return row


def verified_result(session, run, profile):

    results = session.scalars(
        select(DecisionResult).where(
            DecisionResult.analysis_run_id == run.id,
            DecisionResult.profile_id == profile.id,
        )
    ).all()

    require(len(results) == 1)

    result = results[0]

    try:

        payload = result.result_payload

        report = payload["report"]

        digest = calculate_report_sha256(report)

        require(
            payload["result_type"] == SERVICE_CODE

            and run.execution_metadata["result_type"]
            == SERVICE_CODE

            and digest == payload["report_sha256"]

            == run.execution_metadata["report_sha256"]
        )

        require(
            report["profile_id"] == str(profile.id)

            and report["profile_version"] == profile.version

            and report["field_boundary_id"]
            == str(profile.field_boundary_id)

            and datetime.fromisoformat(
                report["profile_cutoff"]
            ) == profile.as_of

            and report["boundary_version"]
            == run.input_parameters["boundary_version"]

            and report["crop_code"]
            == run.input_parameters["crop_code"]

            and report["assessment_year"]
            == run.input_parameters["assessment_year"]

            and report["crop_id"] == str(result.crop_id)

            and report["analysis_version"] == run.method_version
        )

        require(
            report["analysis_status"]
            in ("partial", "insufficient_data")

            and report["analysis_status"]
            == run.execution_metadata["analysis_status"]

            and str(result.id)
            == run.execution_metadata["decision_result_id"]

            and result.result_code
            == f'crop_reference_{report["crop_code"]}'

            and result.category == "crop_suitability"

            and result.status == "insufficient_data"

            and result.confidence_level == "unknown"

            and result.score is None

            and result.score_label is None

            and result.rank is None

            and report["suitability_score"] is None

            and report["rank"] is None

            and report["overall_suitability"]
            == "not_assessed"
        )

        for flag in (
            "prediction_performed",
            "recommendation_generated",
            "external_acquisition_performed",
            "actual_crop_inferred",
        ):

            require(report[flag] is False)

        roles = collect_evidence_roles(report)

        require(
            len(roles)
            == run.execution_metadata["evidence_count"]

            == result.explanation_details[
                "linked_observation_count"
            ]
        )

        return result, report, digest, roles

    except (KeyError, TypeError, ValueError, AttributeError):

        invalid_snapshot()


def verified_evidence(
    session,
    result,
    profile,
    report,
    roles,
):

    rows = session.execute(
        select(
            DecisionEvidence,
            EnvironmentalObservation,
            DataAcquisition,
        )
        .join(
            ProfileObservation,
            (
                ProfileObservation.profile_id
                == DecisionEvidence.profile_id
            )
            & (
                ProfileObservation.observation_id
                == DecisionEvidence.observation_id
            ),
        )
        .join(
            EnvironmentalObservation,
            EnvironmentalObservation.id
            == DecisionEvidence.observation_id,
        )
        .join(
            DataAcquisition,
            DataAcquisition.id
            == EnvironmentalObservation.acquisition_id,
        )
        .where(
            DecisionEvidence.decision_result_id == result.id,

            DecisionEvidence.profile_id == profile.id,

            ProfileObservation.field_boundary_id
            == profile.field_boundary_id,

            EnvironmentalObservation.field_boundary_id
            == profile.field_boundary_id,

            DataAcquisition.field_boundary_id
            == profile.field_boundary_id,
        )
        .order_by(
            EnvironmentalObservation.variable_code_snapshot,
            EnvironmentalObservation.valid_from,
            DecisionEvidence.id,
        )
    ).all()

    actual = {
        item.observation_id: (
            item.evidence_role,
            item.explanation,
        )

        for item, _, _ in rows
    }

    require(
        len(rows) == len(roles)

        and actual == roles
    )

    rainfall = report["constraints"]["annual_rainfall"]

    rainfall_provenance = rainfall["evidence_provenance"]

    rainfall_ids = set(
        rainfall_provenance["observation_ids"]
    )

    scenarios = {
        item["observation_id"]: item

        for item in report["regional_context"]["scenarios"]
    }

    for link, observation, acquisition in rows:

        identifier = str(observation.id)

        require(
            observation.value_status == "present"

            and observation.quality_status
            in ("good", "warning")
        )

        if identifier in rainfall_ids:

            require(
                acquisition.source_code_snapshot
                == rainfall_provenance["source_code"]

                and str(acquisition.id)
                == rainfall_provenance["acquisition_id"]

                and observation.variable_code_snapshot
                == "rain_sum"

                and observation.unit == "mm"
            )

        elif identifier in scenarios:

            scenario = scenarios[identifier]

            require(
                acquisition.source_code_snapshot
                == "fao_gaez_v5"

                and str(acquisition.id)
                == scenario["acquisition_id"]

                and observation.variable_code_snapshot
                == "gaez_suitability_index"

                and observation.numeric_value
                == scenario["suitability_index"]

                and acquisition.payload_sha256
                == scenario["payload_sha256"]
            )

        else:

            invalid_snapshot()

    return rows


def serialize_header(run, profile, result, report, digest):

    return {

        "id": str(run.id),

        "profile_id": str(profile.id),

        "profile_version": profile.version,

        "field_boundary_id": str(profile.field_boundary_id),

        "crop_code": report["crop_code"],

        "gaez_crop_code": report["gaez_crop_code"],

        "common_name": report["common_name"],

        "assessment_year": report["assessment_year"],

        "execution_status": run.status,

        "analysis_status": report["analysis_status"],

        "method_version": run.method_version,

        "profile_cutoff": profile.as_of,

        "started_at": run.started_at,

        "finished_at": run.finished_at,

        "result_id": str(result.id),

        "evidence_count":
            run.execution_metadata["evidence_count"],

        "report_sha256": digest,

        "overall_suitability": "not_assessed",

        "prediction_performed": False,

        "recommendation_generated": False,
    }


@router.get("/runs")
def list_crop_analysis_runs(
    response: Response,

    profile_id: UUID | None = Query(default=None),

    limit: int = Query(default=20, ge=1, le=100),

    offset: int = Query(default=0, ge=0),

    boundary_id: UUID = Depends(get_profile_boundary),

    session: Session = Depends(get_auth_db),
):

    no_store(response)

    query = scoped_runs(boundary_id)

    if profile_id is not None:

        owned_profile = session.scalar(
            select(UnifiedFarmProfile.id).where(
                UnifiedFarmProfile.id == profile_id,

                UnifiedFarmProfile.field_boundary_id
                == boundary_id,
            )
        )

        if owned_profile is None:

            not_found()

        query = query.where(
            AnalysisRun.profile_id == profile_id
        )

    total = session.scalar(
        select(func.count()).select_from(
            query.subquery()
        )
    )

    rows = session.execute(
        query.order_by(
            AnalysisRun.finished_at.desc(),
            AnalysisRun.id,
        )
        .offset(offset)
        .limit(limit)
    ).all()

    items = []

    for run, profile in rows:

        result, report, digest, _ = verified_result(
            session, run, profile
        )

        items.append(
            serialize_header(
                run, profile, result, report, digest
            )
        )

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/runs/{run_id}")
def get_crop_analysis_run(
    run_id: UUID,

    response: Response,

    boundary_id: UUID = Depends(get_profile_boundary),

    session: Session = Depends(get_auth_db),
):

    no_store(response)

    run, profile = find_run(
        session, boundary_id, run_id
    )

    result, report, digest, roles = verified_result(
        session, run, profile
    )

    verified_evidence(
        session, result, profile, report, roles
    )

    return {

        **serialize_header(
            run, profile, result, report, digest
        ),

        "report": report,
    }


@router.get("/runs/{run_id}/evidence")
def get_crop_analysis_evidence(
    run_id: UUID,

    response: Response,

    limit: int = Query(default=50, ge=1, le=100),

    offset: int = Query(default=0, ge=0),

    boundary_id: UUID = Depends(get_profile_boundary),

    session: Session = Depends(get_auth_db),
):

    no_store(response)

    run, profile = find_run(
        session, boundary_id, run_id
    )

    result, report, _, roles = verified_result(
        session, run, profile
    )

    rows = verified_evidence(
        session, result, profile, report, roles
    )

    items = []

    for link, observation, acquisition in rows[
        offset:offset + limit
    ]:

        items.append({

            "observation_id": str(observation.id),

            "acquisition_id": str(acquisition.id),

            "source_code": acquisition.source_code_snapshot,

            "variable_code": observation.variable_code_snapshot,

            "evidence_type": observation.evidence_type,

            "quality_status": observation.quality_status,

            "evidence_role": link.evidence_role,

            "explanation": link.explanation,

            "value": observation.numeric_value,

            "unit": observation.unit,

            "valid_from": observation.valid_from,

            "valid_to": observation.valid_to,
        })

    return {

        "items": items,

        "total": len(rows),

        "limit": limit,

        "offset": offset,
    }
