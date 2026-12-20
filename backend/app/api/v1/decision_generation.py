"""Authenticated creation of saved-profile readiness assessments."""

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
)

from sqlalchemy import select, text

from sqlalchemy.exc import SQLAlchemyError

from app.api.authorization import require_farmer

from app.schemas.auth import UserRegistrationResponse

from app.db.session import get_session_factory

from app.models import (
    DecisionResult,
    UnifiedFarmProfile,
)

from app.repositories.field_repository import FieldRepository

from app.repositories.boundary_repository import BoundaryRepository

from app.api.v1.decision_readiness import (
    RunHeader,
    serialize_header,
    validated_report,
    verify_result,
    evidence_query,
    query_count,
    expected_evidence,
    not_found,
    invalid_snapshot,
    no_store,
)

from app.services.geo_decision.readiness_persistence import (
    DecisionReadinessPersistenceService,
)


router = APIRouter(
    prefix="/intelligence/decisions/readiness",
    tags=["decision-readiness"],
)


class ReadinessGenerationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    profile_id: UUID

    generation_confirmed: StrictBool


class ReadinessGenerationResponse(RunHeader):

    decision_result_count: int

    decision_evidence_count: int

    stored_report_sha256: str

    decision_readiness_assessed: bool

    previous_runs_preserved: bool

    prediction_performed: bool

    crop_recommendations_generated: bool

    external_acquisition_performed: bool


def database_error_code(error):

    original = getattr(
        error,
        "orig",
        None,
    )

    return (
        getattr(
            original,
            "sqlstate",
            None,
        )
        or getattr(
            original,
            "pgcode",
            None,
        )
    )


@router.post(
    "/runs",
    status_code=201,
    response_model=ReadinessGenerationResponse,
)
def generate_readiness_assessment(
    farm_id: UUID,
    field_id: UUID,
    request: ReadinessGenerationRequest,
    response: Response,
    boundary_version: int = Query(
        ...,
        ge=1,
    ),
    current_user: UserRegistrationResponse = Depends(
        require_farmer
    ),
):

    no_store(response)

    if request.generation_confirmed is not True:

        raise HTTPException(
            status_code=422,
            detail=(
                "Explicit confirmation is required "
                "to create a saved readiness assessment."
            ),
            headers={
                "Cache-Control": "no-store"
            },
        )

    try:

        factory = get_session_factory()

        with factory.begin() as session:

            session.execute(
                text(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ"
                )
            )

            field = FieldRepository(
                session
            ).get_owned(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
            )

            if field is None:

                raise not_found()

            boundary = BoundaryRepository(
                session
            ).get_by_version(
                field_id,
                boundary_version,
            )

            if boundary is None:

                raise not_found()

            profile = session.scalar(
                select(UnifiedFarmProfile).where(
                    UnifiedFarmProfile.id == request.profile_id,
                    UnifiedFarmProfile.field_boundary_id == boundary.id,
                )
            )

            if profile is None:

                raise not_found()

            service = DecisionReadinessPersistenceService(
                session=session
            )

            run = service.create(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
                boundary_version=boundary_version,
                profile_id=profile.id,
            )

            session.flush()

            if (
                run.profile_id != profile.id
                or run.service_code != "decision_readiness"
                or run.status != "succeeded"
            ):
                raise invalid_snapshot()

            report, digest = validated_report(
                run,
                profile,
            )

            if (
                report.identity.farm_id != farm_id
                or report.identity.field_id != field_id
                or report.identity.field_boundary_id != boundary.id
                or report.identity.boundary_version != boundary_version
            ):
                raise invalid_snapshot()

            results = session.scalars(
                select(DecisionResult).where(
                    DecisionResult.analysis_run_id == run.id,
                    DecisionResult.profile_id == profile.id,
                )
            ).all()

            if (
                len(results) != 5
                or {row.category for row in results}
                != {
                    item.service_code
                    for item in report.assessments
                }
            ):
                raise invalid_snapshot()

            total_evidence = 0

            for row in results:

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

                if count != len(
                    expected_evidence(assessment)
                ):
                    raise invalid_snapshot()

                total_evidence += count

            result = ReadinessGenerationResponse(
                **serialize_header(
                    run,
                    profile,
                ).model_dump(),
                decision_result_count=len(results),
                decision_evidence_count=total_evidence,
                stored_report_sha256=digest,
                decision_readiness_assessed=True,
                previous_runs_preserved=True,
                prediction_performed=False,
                crop_recommendations_generated=False,
                external_acquisition_performed=False,
            )

        return result

    except HTTPException:

        raise

    except SQLAlchemyError as error:

        code = database_error_code(error)

        if code in (
            "40001",
            "40P01",
            "23505",
        ):

            raise HTTPException(
                status_code=409,
                detail=(
                    "Concurrent readiness assessment conflict. "
                    "Refresh analysis history before retrying."
                ),
                headers={
                    "Cache-Control": "no-store"
                },
            ) from None

        raise HTTPException(
            status_code=503,
            detail=(
                "Decision readiness storage is "
                "temporarily unavailable."
            ),
            headers={
                "Cache-Control": "no-store"
            },
        ) from None

    except (
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
    ):

        raise invalid_snapshot() from None
