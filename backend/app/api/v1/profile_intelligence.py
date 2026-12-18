"""Authenticated Unified Farm Profile snapshot retrieval API."""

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

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
)

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer
from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

from app.models import (
    UnifiedFarmProfile,
    ProfileObservation,
)

from app.repositories.field_repository import (
    FieldRepository,
)

from app.repositories.boundary_repository import (
    BoundaryRepository,
)

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileContextReference,
    ProfileObservationEvidence,
    SectionName,
    SectionStatus,
    EvidenceDisposition,
)


router = APIRouter(
    prefix="/intelligence/profiles",
    tags=["Unified Farm Profiles"],
)


class ResponseModel(BaseModel):

    model_config = ConfigDict(
        extra="ignore",
        allow_inf_nan=False,
    )


class ProfileHeader(ResponseModel):

    id: UUID

    field_boundary_id: UUID

    version: int

    schema_version: str

    generation_version: str

    status: Literal["draft", "partial", "ready"]

    as_of: datetime

    created_at: datetime


class ProfileHistoryResponse(ResponseModel):

    field_boundary_id: UUID

    items: list[ProfileHeader]

    limit: int

    offset: int

    has_more: bool


class EvidenceCounts(ResponseModel):

    linked: int

    usable: int

    reference_only: int

    missing: int

    excluded: int


class ProfileSectionResponse(ResponseModel):

    status: SectionStatus

    data: dict[str, JsonValue]

    source_codes: list[str]

    evidence_counts: EvidenceCounts

    context_references: list[
        ProfileContextReference
    ]

    limitations: list[str]


class ProfileQualityResponse(ResponseModel):

    section_count: int

    available_section_count: int

    section_status: dict[
        SectionName,
        SectionStatus,
    ]

    linked_observation_count: int

    usable_observation_count: int

    reference_only_observation_count: int

    missing_observation_count: int

    excluded_observation_count: int

    quality_status_counts: dict[str, int]

    decision_readiness_assessed: bool

    interpretation: str


class ProfileDetailResponse(ProfileHeader):

    identity: ProfileIdentity

    sections: dict[
        SectionName,
        ProfileSectionResponse,
    ]

    quality_summary: ProfileQualityResponse

    snapshot_only: Literal[True] = True

    interpretation_limitations: list[str]


class ProfileEvidenceResponse(
    ProfileObservationEvidence
):

    section: SectionName

    evidence_role: Literal[
        "primary",
        "supporting",
        "historical",
    ]


class ProfileEvidencePage(ResponseModel):

    profile_id: UUID

    field_boundary_id: UUID

    total: int

    limit: int

    offset: int

    has_more: bool

    items: list[ProfileEvidenceResponse]


INTERNAL_FIELDS = {
    "asset_reference",
    "asset_path",
    "asset_root",
    "file_path",
    "local_path",
    "cache_path",
    "storage_path",
    "credentials",
    "access_token",
    "refresh_token",
    "api_key",
    "raw_payload",
    "request_parameters",
    "evidence_manifest",
}


def no_store(response):

    response.headers["Cache-Control"] = "no-store"


def public_data(value):

    """
    Remove known internal storage and credential fields.

    The profile itself contains selected, processed
    intelligence rather than original provider payloads.
    """

    if isinstance(value, dict):

        return {
            key: public_data(item)
            for key, item in value.items()
            if key.lower() not in INTERNAL_FIELDS
        }

    if isinstance(value, list):

        return [
            public_data(item)
            for item in value
        ]

    return value


def get_profile_boundary(
    farm_id: UUID,
    field_id: UUID,
    boundary_version: int | None = Query(
        default=None,
        ge=1,
    ),
    current_user: UserRegistrationResponse = Depends(
        require_farmer
    ),
    session: Session = Depends(
        get_auth_db
    ),
) -> UUID:

    """
    Resolve only an accessible farm and field boundary.

    Historical profile retrieval does not require
    recalculating current administrative intelligence.
    """

    try:

        field = FieldRepository(
            session
        ).get_owned(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
        )

        if field is None:

            raise HTTPException(
                status_code=404,
                detail="Farm, field or boundary not found.",
            )

        repository = BoundaryRepository(
            session
        )

        boundary = (
            repository.get_latest(field_id)
            if boundary_version is None
            else repository.get_by_version(
                field_id,
                boundary_version,
            )
        )

        if (
            boundary is None
            or boundary.field_id != field_id
        ):

            raise HTTPException(
                status_code=404,
                detail="Farm, field or boundary not found.",
            )

        return boundary.id

    except SQLAlchemyError:

        raise HTTPException(
            status_code=503,
            detail="Profile boundary data is temporarily unavailable.",
        ) from None


def serialize_header(profile):

    return ProfileHeader(
        id=profile.id,
        field_boundary_id=profile.field_boundary_id,
        version=profile.version,
        schema_version=profile.schema_version,
        generation_version=profile.generation_version,
        status=profile.status,
        as_of=profile.as_of,
        created_at=profile.created_at,
    )


def serialize_detail(profile):

    location = profile.location_context

    sections = {
        "location": location,
        "agricultural": profile.agricultural_context,
        **profile.environmental_summary,
    }

    if set(sections) != set(EXPECTED_SECTIONS):

        raise ValueError(
            "Invalid stored profile sections."
        )

    identity = ProfileIdentity.model_validate(
        location["identity"]
    )

    if identity.field_boundary_id != (
        profile.field_boundary_id
    ):

        raise ValueError(
            "Stored profile boundary mismatch."
        )

    return ProfileDetailResponse(

        **serialize_header(profile).model_dump(),

        identity=identity,

        sections={
            name: ProfileSectionResponse.model_validate(
                public_data(sections[name])
            )
            for name in EXPECTED_SECTIONS
        },

        quality_summary=ProfileQualityResponse.model_validate(
            profile.quality_summary
        ),

        interpretation_limitations=[
            "This is a stored profile snapshot.",
            "Intelligence status represents the profile cutoff time.",
            "Forecast freshness must be reassessed before current use.",
            "Source eligibility must be reassessed before new decisions.",
            "Evidence availability does not establish predictive accuracy.",
            "Non-usable evidence is retained for audit only.",
        ],
    )


def find_profile(
    session,
    boundary_id,
    profile_id=None,
):

    statement = select(
        UnifiedFarmProfile
    ).where(
        UnifiedFarmProfile.field_boundary_id
        == boundary_id
    )

    if profile_id is None:

        statement = statement.order_by(
            UnifiedFarmProfile.version.desc()
        ).limit(1)

    else:

        statement = statement.where(
            UnifiedFarmProfile.id == profile_id
        )

    try:

        profile = session.scalar(statement)

    except SQLAlchemyError:

        raise HTTPException(
            status_code=503,
            detail="Profile data is temporarily unavailable.",
        ) from None

    if profile is None:

        raise HTTPException(
            status_code=404,
            detail="Farm profile not found.",
        )

    return profile


@router.get(
    "",
    response_model=ProfileHistoryResponse,
)
def get_profile_history(
    response: Response,
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    boundary_id: UUID = Depends(
        get_profile_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    no_store(response)

    # Retrieve only profile headers, not large manifests.

    statement = select(
        UnifiedFarmProfile.id,
        UnifiedFarmProfile.field_boundary_id,
        UnifiedFarmProfile.version,
        UnifiedFarmProfile.schema_version,
        UnifiedFarmProfile.generation_version,
        UnifiedFarmProfile.status,
        UnifiedFarmProfile.as_of,
        UnifiedFarmProfile.created_at,
    ).where(
        UnifiedFarmProfile.field_boundary_id
        == boundary_id
    ).order_by(
        UnifiedFarmProfile.version.desc()
    ).offset(
        offset
    ).limit(
        limit + 1
    )

    try:

        rows = session.execute(
            statement
        ).mappings().all()

        return ProfileHistoryResponse(
            field_boundary_id=boundary_id,

            items=[
                ProfileHeader.model_validate(
                    dict(row)
                )
                for row in rows[:limit]
            ],

            limit=limit,

            offset=offset,

            has_more=len(rows) > limit,
        )

    except (SQLAlchemyError, ValueError):

        raise HTTPException(
            status_code=503,
            detail="Profile history is temporarily unavailable.",
        ) from None


@router.get(
    "/latest",
    response_model=ProfileDetailResponse,
)
def get_latest_profile(
    response: Response,
    boundary_id: UUID = Depends(
        get_profile_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    no_store(response)

    profile = find_profile(
        session,
        boundary_id,
    )

    try:

        return serialize_detail(profile)

    except (ValueError, KeyError, TypeError):

        raise HTTPException(
            status_code=503,
            detail="Stored profile validation failed.",
        ) from None


@router.get(
    "/{profile_id}",
    response_model=ProfileDetailResponse,
)
def get_profile(
    profile_id: UUID,
    response: Response,
    boundary_id: UUID = Depends(
        get_profile_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    no_store(response)

    profile = find_profile(
        session,
        boundary_id,
        profile_id,
    )

    try:

        return serialize_detail(profile)

    except (ValueError, KeyError, TypeError):

        raise HTTPException(
            status_code=503,
            detail="Stored profile validation failed.",
        ) from None


@router.get(
    "/{profile_id}/evidence",
    response_model=ProfileEvidencePage,
)
def get_profile_evidence(
    profile_id: UUID,
    response: Response,
    section: SectionName | None = Query(
        default=None
    ),
    disposition: EvidenceDisposition | None = Query(
        default=None
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    boundary_id: UUID = Depends(
        get_profile_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    no_store(response)

    profile = find_profile(
        session,
        boundary_id,
        profile_id,
    )

    try:

        quality = profile.quality_summary

        manifest = quality["evidence_manifest"]

        if len(manifest) != (
            quality["linked_observation_count"]
        ):

            raise ValueError(
                "Invalid evidence manifest count."
            )

        matching = [
            row
            for row in manifest
            if (
                section is None
                or row["section"] == section
            )
            and (
                disposition is None
                or row["disposition"] == disposition
            )
        ]

        page = [
            ProfileEvidenceResponse.model_validate(row)
            for row in matching[offset:offset + limit]
        ]

        if page:

            identifiers = [
                item.observation_id
                for item in page
            ]

            links = session.execute(
                select(
                    ProfileObservation.observation_id,
                    ProfileObservation.evidence_role,
                ).where(
                    ProfileObservation.profile_id
                    == profile.id,

                    ProfileObservation.field_boundary_id
                    == boundary_id,

                    ProfileObservation.observation_id.in_(
                        identifiers
                    ),
                )
            ).all()

            stored_roles = dict(links)

            if len(stored_roles) != len(page):

                raise ValueError(
                    "Evidence relationship count mismatch."
                )

            for item in page:

                if (
                    item.field_boundary_id != boundary_id
                    or stored_roles.get(item.observation_id)
                    != item.evidence_role
                ):

                    raise ValueError(
                        "Invalid stored evidence relationship."
                    )

                if (
                    item.disposition != "usable"
                    and item.evidence_role != "supporting"
                ):

                    raise ValueError(
                        "Invalid evidence classification."
                    )

        return ProfileEvidencePage(
            profile_id=profile.id,
            field_boundary_id=boundary_id,
            total=len(matching),
            limit=limit,
            offset=offset,
            has_more=offset + len(page) < len(matching),
            items=page,
        )

    except (
        SQLAlchemyError,
        ValueError,
        KeyError,
        TypeError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Stored profile evidence validation failed.",
        ) from None
