"""Authenticated Unified Farm Profile generation API."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, StrictBool, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer
from app.schemas.auth import UserRegistrationResponse
from app.db.session import get_session_factory
from app.repositories.field_repository import FieldRepository
from app.repositories.boundary_repository import BoundaryRepository

from app.api.v1.profile_intelligence import (
    ProfileHeader,
    serialize_header,
)

from app.services.farm_profile.profile_fusion import ProfileFusionError

from app.services.farm_profile.profile_persistence import (
    FarmProfilePersistenceService,
    ProfilePersistenceError,
)


router = APIRouter(
    prefix="/intelligence/profiles",
    tags=["Unified Farm Profiles"],
)


class ProfileGenerationRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    confirm_profile_generation: StrictBool

    @field_validator("confirm_profile_generation")
    @classmethod
    def validate_confirmation(cls, value):

        if value is not True:
            raise ValueError(
                "Explicit profile generation confirmation is required."
            )

        return value


class ProfileGenerationResponse(ProfileHeader):

    linked_observation_count: int

    decision_readiness_assessed: Literal[False] = False

    external_acquisition_performed: Literal[False] = False

    previous_versions_preserved: Literal[True] = True


def get_profile_write_session():

    with get_session_factory()() as session:
        yield session


def database_error_code(error):

    original = getattr(error, "orig", None)

    return (
        getattr(original, "sqlstate", None)
        or getattr(original, "pgcode", None)
    )


@router.post(
    "",
    response_model=ProfileGenerationResponse,
    status_code=201,
)
def generate_profile(
    farm_id: UUID,
    field_id: UUID,
    request: ProfileGenerationRequest,
    response: Response,
    boundary_version: int = Query(ge=1),
    current_user: UserRegistrationResponse = Depends(require_farmer),
    session: Session = Depends(get_profile_write_session),
):

    response.headers["Cache-Control"] = "no-store"

    try:

        with session.begin():

            session.execute(
                text("""
                    SET TRANSACTION
                    ISOLATION LEVEL REPEATABLE READ,
                    READ WRITE
                """)
            )

            field = FieldRepository(session).get_owned(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
                for_update=True,
            )

            if field is None:

                raise HTTPException(
                    status_code=404,
                    detail="Farm, field or boundary not found.",
                )

            boundary = BoundaryRepository(session).get_by_version(
                field_id,
                boundary_version,
            )

            if (
                boundary is None
                or boundary.field_id != field_id
            ):

                raise HTTPException(
                    status_code=404,
                    detail="Farm, field or boundary not found.",
                )

            profile = FarmProfilePersistenceService(session).create(
                owner_id=current_user.id,
                farm_id=farm_id,
                field_id=field_id,
                boundary_version=boundary_version,
            )

            if profile.field_boundary_id != boundary.id:

                raise ProfilePersistenceError(
                    "Generated profile boundary mismatch."
                )

            quality = profile.quality_summary

            if quality["decision_readiness_assessed"] is not False:

                raise ProfilePersistenceError(
                    "Unexpected decision readiness state."
                )

            result = ProfileGenerationResponse(
                **serialize_header(profile).model_dump(),
                linked_observation_count=quality[
                    "linked_observation_count"
                ],
                decision_readiness_assessed=False,
                external_acquisition_performed=False,
                previous_versions_preserved=True,
            )

        return result

    except HTTPException:

        raise

    except SQLAlchemyError as error:

        code = database_error_code(error)

        if code in ("40001", "40P01", "23505"):

            raise HTTPException(
                status_code=409,
                detail=(
                    "Concurrent profile creation conflict. "
                    "Refresh profile history before retrying."
                ),
            ) from None

        raise HTTPException(
            status_code=503,
            detail="Profile storage is temporarily unavailable.",
        ) from None

    except (
        ProfileFusionError,
        ProfilePersistenceError,
        ValueError,
        KeyError,
        TypeError,
    ):

        raise HTTPException(
            status_code=409,
            detail=(
                "Profile generation could not be completed "
                "because the stored evidence requires review."
            ),
        ) from None
