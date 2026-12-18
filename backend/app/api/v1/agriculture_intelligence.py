"""Authenticated, read-only Agricultural Intelligence API."""

import logging

from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pydantic import BaseModel, Field

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

from app.models.data_acquisition import DataAcquisition

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.agriculture.agriculture_asset_store import (
    AgricultureAssetStore,
)


logger = logging.getLogger(__name__)

SOURCE_CODE = "fao_gaez_v5"

VARIABLE_CODE = "gaez_suitability_index"

ASSET_ROOT = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "acquisitions"
    / "agriculture"
)


router = APIRouter(
    prefix="/intelligence/agriculture",
    tags=["Agricultural Intelligence"],
)


LIMITATIONS = [
    "Historical regional agro-ecological model estimates.",
    "Native spatial resolution is 30 arc seconds.",
    "Area-weighted results are not direct farm measurements.",
    "Suitability indices are not probabilities of crop success.",
    "Results depend on the selected management scenario.",
    "Historical reference periods are not current crop conditions.",
    "These results are not yield predictions.",
    "These results are not crop recommendations.",
    "Full original source raster checksums were not verified.",
]


class AgriculturalAcquisitionResponse(BaseModel):

    id: UUID

    field_boundary_id: UUID

    source_code: str

    provider: str

    dataset_version: str | None

    license_identifier: str | None

    attribution: str | None

    status: str

    crop_code: str | None

    reference_period: str | None

    management: str | None

    climate_model: str | None

    started_at: datetime | None

    finished_at: datetime | None

    payload_sha256: str | None

    error_code: str | None


class SuitabilitySummary(BaseModel):

    weighted_index_native: float

    weighted_index_0_100: float = Field(
        ge=0,
        le=100,
    )

    minimum_index_native: float

    maximum_index_native: float

    minimum_index_0_100: float = Field(
        ge=0,
        le=100,
    )

    maximum_index_0_100: float = Field(
        ge=0,
        le=100,
    )


class SuitabilityClassResponse(BaseModel):

    class_code: int

    class_label: str

    intersection_area_m2: float = Field(ge=0)

    field_coverage_percent: float = Field(
        ge=0,
        le=100.001,
    )


class AgriculturalObservationResponse(BaseModel):

    id: UUID

    acquisition_id: UUID

    field_boundary_id: UUID

    source_code: str

    provider: str

    dataset_version: str | None

    crop_code: str

    reference_period: str

    management: str

    climate_model: str

    suitability_index: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    unit: str | None

    value_status: str

    missing_reason: str | None

    evidence_type: str

    quality_status: str

    quality_flags: list[str]

    valid_from: datetime | None

    valid_to: datetime | None

    native_spatial_resolution: str | None

    source_crs: str | None

    spatial_support: str

    aggregation_method: str | None

    field_area_m2: float = Field(gt=0)

    native_cell_count: int = Field(ge=0)

    valid_cell_count: int = Field(ge=0)

    valid_area_fraction: float = Field(
        ge=0,
        le=1,
    )

    minimum_valid_fraction: float = Field(
        ge=0,
        le=1,
    )

    publishable: bool

    class_distribution: list[SuitabilityClassResponse]

    summary: SuitabilitySummary | None

    processing_version: str

    adapter_version: str

    decision_readiness_assessed: bool

    limitations: list[str]

    attribution: str | None


class AgriculturalRasterProvenance(BaseModel):

    indicator: str

    object_name: str

    generation: str

    size_bytes: int = Field(gt=0)

    provider_crc32c: str


class AgriculturalProvenanceResponse(BaseModel):

    acquisition_id: UUID

    field_boundary_id: UUID

    source_code: str

    provider: str

    dataset_version: str

    crop_code: str

    reference_period: str

    management: str

    climate_model: str

    scenario: str

    resolution_degrees: float

    native_crs: str

    area_crs: str

    license_identifier: str | None

    attribution: str | None

    adapter_version: str

    payload_sha256: str

    source_generation_pinned: bool

    full_source_checksum_verified: bool

    assets: list[AgriculturalRasterProvenance]

    limitations: list[str]


def get_authorized_boundary(

    farm_id: UUID,

    field_id: UUID,

    boundary_version: int = Query(
        ge=1
    ),

    current_user: UserRegistrationResponse = Depends(
        require_farmer
    ),

    session: Session = Depends(
        get_auth_db
    ),

) -> UUID:

    boundary_id = session.scalar(

        text("""
            SELECT b.id

            FROM field_boundaries AS b

            JOIN fields AS f
                ON f.id = b.field_id

            JOIN farms AS fa
                ON fa.id = f.farm_id

            WHERE fa.id = :farm_id
              AND f.id = :field_id
              AND fa.owner_id = :owner_id
              AND b.version = :boundary_version
              AND fa.is_active = TRUE
              AND f.is_active = TRUE
              AND ST_SRID(b.geometry) = 4326
              AND ST_IsValid(b.geometry)
              AND NOT ST_IsEmpty(b.geometry)
        """),

        {
            "farm_id": farm_id,
            "field_id": field_id,
            "owner_id": current_user.id,
            "boundary_version": boundary_version,
        },

    )

    if boundary_id is None:

        raise HTTPException(
            status_code=404,
            detail="Farm, field or boundary not found.",
        )

    return boundary_id


def prevent_private_caching(response):

    response.headers["Cache-Control"] = (
        "private, no-store"
    )


def get_acquisition(
    session,
    boundary_id,
    acquisition_id,
):

    acquisition = session.scalar(

        select(DataAcquisition)

        .where(
            DataAcquisition.id == acquisition_id,
            DataAcquisition.field_boundary_id == boundary_id,
            DataAcquisition.source_code_snapshot == SOURCE_CODE,
        )

    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Agricultural acquisition not found.",
        )

    return acquisition


def serialize_acquisition(acquisition):

    parameters = acquisition.request_parameters or {}

    return AgriculturalAcquisitionResponse(

        id=acquisition.id,

        field_boundary_id=acquisition.field_boundary_id,

        source_code=acquisition.source_code_snapshot,

        provider=acquisition.provider_snapshot,

        dataset_version=acquisition.dataset_version_snapshot,

        license_identifier=acquisition.license_identifier_snapshot,

        attribution=acquisition.attribution_snapshot,

        status=acquisition.status,

        crop_code=parameters.get("crop_code"),

        reference_period=parameters.get("reference_period"),

        management=parameters.get("management"),

        climate_model=parameters.get("climate_model"),

        started_at=acquisition.started_at,

        finished_at=acquisition.finished_at,

        payload_sha256=acquisition.payload_sha256,

        error_code=acquisition.error_code,

    )


def serialize_observation(
    observation,
    acquisition,
):

    metadata = observation.processing_metadata

    publishable = (

        metadata["publishable"] is True

        and acquisition.status == "succeeded"

        and observation.value_status == "present"

        and observation.numeric_value is not None

    )

    return AgriculturalObservationResponse(

        id=observation.id,

        acquisition_id=acquisition.id,

        field_boundary_id=observation.field_boundary_id,

        source_code=acquisition.source_code_snapshot,

        provider=acquisition.provider_snapshot,

        dataset_version=acquisition.dataset_version_snapshot,

        crop_code=metadata["crop_code"],

        reference_period=metadata["reference_period"],

        management=metadata["management"],

        climate_model=metadata["climate_model"],

        suitability_index=(
            observation.numeric_value
            if publishable
            else None
        ),

        unit=observation.unit,

        value_status=(
            "present"
            if publishable
            else "missing"
        ),

        missing_reason=(
            None
            if publishable
            else (
                observation.missing_reason
                or "Suitability evidence withheld."
            )
        ),

        evidence_type=observation.evidence_type,

        quality_status=observation.quality_status,

        quality_flags=observation.quality_flags,

        valid_from=observation.valid_from,

        valid_to=observation.valid_to,

        native_spatial_resolution=(
            observation.native_spatial_resolution
        ),

        source_crs=observation.source_crs,

        spatial_support=observation.spatial_support,

        aggregation_method=observation.aggregation_method,

        field_area_m2=metadata["field_area_m2"],

        native_cell_count=metadata["native_cell_count"],

        valid_cell_count=metadata["valid_cell_count"],

        valid_area_fraction=metadata["valid_area_fraction"],

        minimum_valid_fraction=metadata["minimum_valid_fraction"],

        publishable=publishable,

        class_distribution=metadata["class_distribution"],

        summary=(
            metadata["summary"]
            if publishable
            else None
        ),

        processing_version=observation.processing_version,

        adapter_version=metadata["adapter_version"],

        decision_readiness_assessed=False,

        limitations=LIMITATIONS,

        attribution=acquisition.attribution_snapshot,

    )


@router.get(
    "/acquisitions",
    response_model=list[AgriculturalAcquisitionResponse],
)
def list_agricultural_acquisitions(

    response: Response,

    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),

    session: Session = Depends(
        get_auth_db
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

):

    prevent_private_caching(response)

    acquisitions = session.scalars(

        select(DataAcquisition)

        .where(
            DataAcquisition.field_boundary_id == boundary_id,
            DataAcquisition.source_code_snapshot == SOURCE_CODE,
        )

        .order_by(
            DataAcquisition.started_at.desc().nulls_last(),
            DataAcquisition.id.desc(),
        )

        .offset(offset)

        .limit(limit)

    ).all()

    return [

        serialize_acquisition(acquisition)

        for acquisition in acquisitions

    ]


@router.get(
    "/acquisitions/{acquisition_id}/observations",
    response_model=list[AgriculturalObservationResponse],
)
def list_agricultural_observations(

    acquisition_id: UUID,

    response: Response,

    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),

    session: Session = Depends(
        get_auth_db
    ),

):

    prevent_private_caching(response)

    acquisition = get_acquisition(
        session,
        boundary_id,
        acquisition_id,
    )

    observations = session.scalars(

        select(EnvironmentalObservation)

        .where(
            EnvironmentalObservation.acquisition_id
            == acquisition.id,

            EnvironmentalObservation.field_boundary_id
            == boundary_id,

            EnvironmentalObservation.source_id
            == acquisition.source_id,

            EnvironmentalObservation.variable_code_snapshot
            == VARIABLE_CODE,
        )

        .order_by(
            EnvironmentalObservation.id
        )

    ).all()

    try:

        return [

            serialize_observation(
                observation,
                acquisition,
            )

            for observation in observations

        ]

    except (KeyError, TypeError, ValueError):

        raise HTTPException(

            status_code=409,

            detail=(
                "Stored agricultural evidence "
                "requires review."
            ),

        ) from None


@router.get(
    "/acquisitions/{acquisition_id}/provenance",
    response_model=AgriculturalProvenanceResponse,
)
def get_agricultural_provenance(

    acquisition_id: UUID,

    response: Response,

    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),

    session: Session = Depends(
        get_auth_db
    ),

):

    prevent_private_caching(response)

    acquisition = get_acquisition(
        session,
        boundary_id,
        acquisition_id,
    )

    if not acquisition.asset_reference:

        raise HTTPException(
            status_code=404,
            detail="Agricultural evidence asset unavailable.",
        )

    try:

        if acquisition.asset_reference != (
            f"sha256/{acquisition.payload_sha256}.json"
        ):

            raise ValueError(
                "Manifest reference mismatch."
            )

        manifest = AgricultureAssetStore(
            ASSET_ROOT
        ).load(
            acquisition.asset_reference
        )

        if manifest["field_boundary_id"] != str(
            boundary_id
        ):

            raise ValueError(
                "Manifest boundary mismatch."
            )

        provenance = manifest[
            "acquisition"
        ]["provenance"]

        parameters = acquisition.request_parameters or {}

        for key in (
            "crop_code",
            "reference_period",
            "management",
            "climate_model",
        ):

            if provenance[key] != parameters.get(key):

                raise ValueError(
                    "Acquisition scenario mismatch."
                )

        assets = [

            AgriculturalRasterProvenance(

                indicator=indicator,

                object_name=asset["object_name"],

                generation=asset["generation"],

                size_bytes=asset["size_bytes"],

                provider_crc32c=asset["crc32c"],

            )

            for indicator, asset in sorted(
                provenance["assets"].items()
            )

        ]

        return AgriculturalProvenanceResponse(

            acquisition_id=acquisition.id,

            field_boundary_id=boundary_id,

            source_code=provenance["source_code"],

            provider=provenance["provider"],

            dataset_version=provenance["dataset_version"],

            crop_code=provenance["crop_code"],

            reference_period=provenance["reference_period"],

            management=provenance["management"],

            climate_model=provenance["climate_model"],

            scenario=provenance["scenario"],

            resolution_degrees=provenance["resolution_degrees"],

            native_crs=provenance["native_crs"],

            area_crs=provenance["area_crs"],

            license_identifier=(
                acquisition.license_identifier_snapshot
            ),

            attribution=acquisition.attribution_snapshot,

            adapter_version=provenance["adapter_version"],

            payload_sha256=acquisition.payload_sha256,

            source_generation_pinned=(
                provenance["source_generation_pinned"]
            ),

            full_source_checksum_verified=(
                provenance["full_source_checksum_verified"]
            ),

            assets=assets,

            limitations=LIMITATIONS,

        )

    except Exception as error:

        logger.warning(
            "Agricultural provenance validation failed: %s",
            type(error).__name__,
        )

        raise HTTPException(

            status_code=409,

            detail=(
                "Stored agricultural provenance "
                "could not be verified."
            ),

        ) from None
# Governed agricultural acquisition endpoint

from typing import Literal

from pydantic import ConfigDict, StrictBool, model_validator

from sqlalchemy.exc import SQLAlchemyError

from app.services.agriculture.agriculture_persistence import (
    AgriculturePersistenceService,
    AgriculturePersistenceError,
)


class AgriculturalAcquisitionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    crop_code: Literal[
        "CSV",
        "SOY",
        "ALF",
    ]

    period_code: Literal[
        "HP0120",
    ]

    management_code: Literal[
        "LRLM",
    ]

    provider_coordinate_sharing_confirmed: StrictBool

    @model_validator(mode="after")
    def validate_consent(self):

        if self.provider_coordinate_sharing_confirmed is not True:

            raise ValueError(
                "Explicit external agricultural data "
                "access consent is required."
            )

        return self


@router.post(
    "/acquisitions",
    response_model=AgriculturalAcquisitionResponse,
    status_code=201,
)
def create_agricultural_acquisition(

    farm_id: UUID,

    field_id: UUID,

    request: AgriculturalAcquisitionRequest,

    response: Response,

    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),

    current_user: UserRegistrationResponse = Depends(
        require_farmer
    ),

    session: Session = Depends(
        get_auth_db
    ),

):

    prevent_private_caching(response)

    try:

        service = AgriculturePersistenceService(

            session=session,

            asset_store=AgricultureAssetStore(
                ASSET_ROOT
            ),

        )

        acquisition = service.acquire(

            owner_id=current_user.id,

            farm_id=farm_id,

            field_id=field_id,

            boundary_id=boundary_id,

            crop=request.crop_code,

            period=request.period_code,

            management=request.management_code,

            coordinate_sharing_confirmed=(
                request.provider_coordinate_sharing_confirmed
            ),

        )

        result = serialize_acquisition(
            acquisition
        )

        session.commit()

        return result

    except AgriculturePersistenceError:

        session.rollback()

        raise HTTPException(

            status_code=409,

            detail=(
                "Agricultural acquisition is not permitted "
                "or the source requires configuration."
            ),

        ) from None

    except SQLAlchemyError as error:

        session.rollback()

        logger.warning(
            "Agricultural database failure: %s",
            type(error).__name__,
        )

        raise HTTPException(

            status_code=503,

            detail=(
                "Agricultural evidence storage "
                "is temporarily unavailable."
            ),

        ) from None

    except Exception as error:

        session.rollback()

        logger.error(
            "Agricultural acquisition failure: %s",
            type(error).__name__,
        )

        raise HTTPException(

            status_code=500,

            detail=(
                "Agricultural acquisition could "
                "not be completed."
            ),

        ) from None
