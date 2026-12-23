"""Authenticated, read-only water analytical reports."""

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

from app.services.geo_decision.water_profile_adapter import (
    analyze_saved_water,
)
from app.services.geo_decision.water_profile_adapter import finite as finite_number
from app.services.geo_decision.water_analysis_persistence import (
    SERVICE_CODE,
    calculate_report_sha256,
    collect_evidence_roles,
    verify_context_references,
    FLAGS,
)


router = APIRouter(
    prefix="/intelligence/decisions/water-analysis",
    tags=["Water Analytical Intelligence"],
)


def not_found():

    raise HTTPException(
        status_code=404,
        detail="Water analysis not found.",
        headers={"Cache-Control": "no-store"},
    )


def invalid_snapshot():

    raise HTTPException(
        status_code=409,
        detail="Stored water analytical integrity verification failed.",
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

    run, profile = row
    if profile.field_boundary_id != boundary_id or run.id != run_id or run.service_code != SERVICE_CODE or run.status != "succeeded":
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
        meta = run.execution_metadata
        identity = {
            "profile_id": str(profile.id),
            "profile_version": profile.version,
            "field_boundary_id": str(profile.field_boundary_id),
            "boundary_version": report["boundary_version"],
            "assessment_year": report["assessment_year"],
        }
        require(
            run.service_code == SERVICE_CODE
            and run.status == "succeeded"
            and run.profile_id == result.profile_id == profile.id
            and result.analysis_run_id == run.id
            and payload["result_type"] == meta["result_type"] == SERVICE_CODE
            and digest == payload["report_sha256"] == meta["report_sha256"]
            and all(report.get(key) == value for key, value in identity.items())
            and all(run.input_parameters.get(key) == value for key, value in identity.items())
            and all(run.feature_snapshot.get(key) == value for key, value in identity.items())
            and type(report["boundary_version"]) is int and report["boundary_version"] >= 1
            and datetime.fromisoformat(report["profile_cutoff"]) == profile.as_of
            and run.feature_snapshot["profile_cutoff"] == report["profile_cutoff"]
            and report["analysis_version"] == run.method_version == run.feature_snapshot["analysis_version"]
            and run.feature_snapshot["selected_batch_id"] == report["rainfall_source_provenance"]["selected_batch_id"]
            and report["analysis_status"] == meta["analysis_status"]
            and str(result.id) == meta["decision_result_id"]
            and result.result_code == SERVICE_CODE
            and result.category == "water" and result.crop_id is None
            and result.confidence_level == "unknown"
            and result.score is None and result.score_label is None and result.rank is None
            and result.valid_until is None
        )

        for flag in FLAGS:
            require(report[flag] is False and meta[flag] is False)

        roles, available = collect_evidence_roles(report)
        expected_status = "available" if available else "insufficient_data"
        require(
            expected_status == result.status == meta["result_status"]
            and len(roles) == meta["evidence_count"]
            == result.explanation_details["linked_observation_count"]
            and result.explanation_details["analysis_status"] == report["analysis_status"]
            and result.explanation_details["context_reference_count"] == report["context_reference_count"] == meta["context_reference_count"]
            and result.explanation_details["context_reference_ids"] == report["context_reference_ids"] == run.feature_snapshot["context_reference_ids"]
            and result.explanation_details["descriptive_evidence_available"] is available
            and report["assessment_year"] <= profile.as_of.year
        )
        verify_context_references(profile, report)
        return result, report, digest, roles
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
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

    # Reconstruct the stored report from the same saved profile and database
    # observations. This checks numerical values and processing provenance,
    # not only the persisted report digest.
    try:
        reconstructed = analyze_saved_water(
            session, profile, report["assessment_year"]
        )
        # PostgreSQL sessions can represent the same instant with a different
        # UTC offset. Compare the actual instant before normalizing display.
        require(datetime.fromisoformat(reconstructed["profile_cutoff"])
                == datetime.fromisoformat(report["profile_cutoff"]))
        reconstructed = {**reconstructed, "profile_cutoff": report["profile_cutoff"]}
        require(reconstructed == report)
        sources = {item["acquisition_id"]: item
                   for item in report["rainfall_source_provenance"]["sources"]}
        static = {
            item["observation_id"]: (code, item)
            for name in ("soil", "terrain")
            for code, item in report[name + "_context"]["indicators"].items()
            if item["status"] == "available"
        }
        for link, observation, acquisition in rows:
            require(
                link.profile_id == profile.id
                and link.decision_result_id == result.id
                and link.observation_id == observation.id
                and observation.field_boundary_id == profile.field_boundary_id
                and acquisition.field_boundary_id == profile.field_boundary_id
                and observation.acquisition_id == acquisition.id
                and observation.value_status == "present"
                and observation.quality_status in ("good", "warning")
                and finite_number(observation.numeric_value)
            )
            identifier = str(observation.id)
            if identifier in static:
                code, item = static[identifier]
                require(
                    link.evidence_role == "contextual"
                    and observation.variable_code_snapshot == code
                    and str(acquisition.id) == item["acquisition_id"]
                    and acquisition.source_code_snapshot == item["source_code"]
                    and observation.temporal_kind == "static"
                    and observation.unit == item["unit"]
                    and observation.numeric_value == item["value"]
                    and observation.evidence_type == item["evidence_type"]
                    and observation.quality_status == item["quality_status"]
                    and observation.spatial_support == item["spatial_support"]
                )
            else:
                source = sources.get(str(acquisition.id))
                require(source is not None)
                require(
                    source["source_code"] == acquisition.source_code_snapshot
                    and source["asset_sha256"] == acquisition.payload_sha256
                    and observation.variable_code_snapshot == "rain_sum"
                    and observation.evidence_type == "reanalysis"
                    and observation.processing_metadata["model"] == source["model"] == "era5"
                    and observation.processing_metadata["climate_batch_id"]
                    == report["rainfall_source_provenance"]["selected_batch_id"]
                    and isinstance(observation.processing_metadata["local_date"], str)
                )
    except (RuntimeError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
        invalid_snapshot()
    return rows


def serialize_header(run, profile, result, report, digest):
    return {
        "id": str(run.id),
        "profile_id": str(profile.id),
        "profile_version": profile.version,
        "field_boundary_id": str(profile.field_boundary_id),
        "boundary_version": report["boundary_version"],
        "assessment_year": report["assessment_year"],
        "execution_status": run.status,
        "analysis_status": report["analysis_status"],
        "result_status": result.status,
        "method_version": run.method_version,
        "profile_cutoff": profile.as_of,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "result_id": str(result.id),
        "evidence_count": run.execution_metadata["evidence_count"],
        "context_reference_count": report["context_reference_count"],
        "rainfall_status": report["rainfall"]["analysis_status"],
        "watershed_status": report["watershed_context"]["status"],
        "soil_status": report["soil_context"]["status"],
        "terrain_status": report["terrain_context"]["status"],
        "report_sha256": digest,
        **{flag: False for flag in FLAGS},
    }


@router.get("/runs")
def list_water_analysis_runs(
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

        require(run.service_code == SERVICE_CODE and run.status == "succeeded"
                and profile.field_boundary_id == boundary_id
                and (profile_id is None or profile.id == profile_id))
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
def get_water_analysis_run(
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
def get_water_analysis_evidence(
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

            "model": (observation.processing_metadata or {}).get("model") if observation.temporal_kind != "static" else None,
            "local_date": (observation.processing_metadata or {}).get("local_date") if observation.temporal_kind != "static" else None,
            "temporal_kind": observation.temporal_kind,
            "spatial_support": observation.spatial_support,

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
