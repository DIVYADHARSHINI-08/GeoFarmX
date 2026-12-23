"""Authenticated generation of saved-profile climate reference reports."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.authorization import require_farmer
from app.schemas.auth import UserRegistrationResponse
from app.db.session import get_session_factory
from app.repositories.field_repository import FieldRepository
from app.repositories.boundary_repository import BoundaryRepository
from app.models.unified_farm_profile import UnifiedFarmProfile
from app.api.v1.decision_generation import database_error_code
from app.api.v1.climate_analysis_intelligence import (
    not_found,
    invalid_snapshot,
    no_store,
    serialize_header,
    verified_result,
    verified_evidence,
)
from app.services.geo_decision.climate_analysis_persistence import (
    SERVICE_CODE,
    ClimateAnalysisPersistenceService,
)


router = APIRouter(
    prefix="/intelligence/decisions/climate-analysis",
    tags=["Climate Analytical Intelligence"],
)


class ClimateAnalysisGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    assessment_year: StrictInt = Field(ge=1950, le=9998)
    generation_confirmed: StrictBool


class SeasonalSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complete_periods: StrictInt = Field(ge=0, le=5)
    partial_periods: StrictInt = Field(ge=0, le=5)
    no_data_periods: StrictInt = Field(ge=0, le=5)


class ClimateAnalysisGenerationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    profile_id: UUID
    profile_version: int
    field_boundary_id: UUID
    boundary_version: int = Field(ge=1)
    assessment_year: int
    execution_status: Literal["succeeded"]
    analysis_status: Literal["complete", "partial", "insufficient_data"]
    result_status: Literal["available", "insufficient_data"]
    method_version: str
    profile_cutoff: datetime
    started_at: datetime
    finished_at: datetime
    result_id: UUID
    evidence_count: int = Field(ge=0)
    report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    seasonal_summary: SeasonalSummary
    prediction_performed: Literal[False]
    recommendation_generated: Literal[False]
    climate_normal_assessed: Literal[False]
    trend_assessed: Literal[False]
    external_acquisition_performed: Literal[False]
    previous_runs_preserved: Literal[True]


def request_error(detail):
    raise HTTPException(
        status_code=422,
        detail=detail,
        headers={"Cache-Control": "no-store"},
    )


@router.post(
    "/runs",
    status_code=201,
    response_model=ClimateAnalysisGenerationResponse,
)
def generate_climate_analysis(
    farm_id: UUID,
    field_id: UUID,
    request: ClimateAnalysisGenerationRequest,
    response: Response,
    boundary_version: int = Query(..., ge=1),
    current_user: UserRegistrationResponse = Depends(require_farmer),
):
    no_store(response)

    if request.generation_confirmed is not True:
        request_error(
            "Explicit confirmation is required to create a saved climate analysis."
        )

    try:
        factory = get_session_factory()

        with factory.begin() as session:
            session.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            )

            field = FieldRepository(session).get_owned(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
            )
            if field is None or field.id != field_id:
                not_found()

            boundary = BoundaryRepository(session).get_by_version(
                field_id, boundary_version
            )
            if (boundary is None or boundary.field_id != field_id
                    or boundary.version != boundary_version):
                not_found()

            profile = session.scalar(
                select(UnifiedFarmProfile).where(
                    UnifiedFarmProfile.id == request.profile_id,
                    UnifiedFarmProfile.field_boundary_id == boundary.id,
                    UnifiedFarmProfile.status.in_(("partial", "ready")),
                )
            )
            if (profile is None or profile.id != request.profile_id
                    or profile.field_boundary_id != boundary.id):
                not_found()

            # A partial cutoff year is allowed, but a later year is not.
            if request.assessment_year > profile.as_of.year:
                request_error(
                    "Assessment year cannot be later than the saved profile cutoff year."
                )

            run = ClimateAnalysisPersistenceService(session=session).create(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
                boundary_version=boundary_version,
                profile_id=profile.id,
                year=request.assessment_year,
            )
            session.flush()

            if (
                run.profile_id != profile.id
                or run.service_code != SERVICE_CODE
                or run.status != "succeeded"
            ):
                invalid_snapshot()

            result, report, digest, roles = verified_result(
                session, run, profile
            )

            if (
                result.analysis_run_id != run.id
                or result.profile_id != profile.id
                or report["profile_id"] != str(request.profile_id)
                or report["field_boundary_id"] != str(boundary.id)
                or report["boundary_version"] != boundary_version
                or report["assessment_year"] != request.assessment_year
            ):
                invalid_snapshot()

            rows = verified_evidence(session, result, profile, report, roles)
            if len(rows) != len(roles):
                invalid_snapshot()

            # Validate the public response before the transaction commits.
            payload = ClimateAnalysisGenerationResponse(
                **serialize_header(run, profile, result, report, digest),
                previous_runs_preserved=True,
            )

        return payload

    except HTTPException:
        raise

    except SQLAlchemyError as error:
        if database_error_code(error) in ("40001", "40P01", "23505"):
            raise HTTPException(
                status_code=409,
                detail="Concurrent climate analysis conflict. Refresh history before retrying.",
                headers={"Cache-Control": "no-store"},
            ) from None

        raise HTTPException(
            status_code=503,
            detail="Climate analytical storage is temporarily unavailable.",
            headers={"Cache-Control": "no-store"},
        ) from None

    except (RuntimeError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        invalid_snapshot()
