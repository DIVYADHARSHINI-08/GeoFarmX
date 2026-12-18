"""Authenticated, read-only GeoFarmX Hydrological Intelligence API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
)

from geoalchemy2.shape import to_shape

from pydantic import BaseModel, ConfigDict

from shapely.errors import GEOSException

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.auth import get_auth_db

from app.api.v1.soil_intelligence import (
    get_authorized_boundary,
)

from app.models.field_boundary import FieldBoundary

from app.services.hydrology.hydrology_processing import (
    validate_polygon,
)

from app.services.hydrology.hydrology_repository import (
    analyze_registered_field,
)


router = APIRouter(
    prefix="/intelligence/hydrology",
    tags=["Hydrological Intelligence"],
)


HydrologyStatus = Literal[
    "complete",
    "partial",
    "no_data",
    "inconsistent",
    "not_configured",
]

BasinLevel = Literal[6, 8]


class HydrologyResponseBase(BaseModel):

    model_config = ConfigDict(
        extra="ignore",
        allow_inf_nan=False,
    )


class GeometryRepairResponse(
    HydrologyResponseBase
):

    repair_version: str | None = None

    repair_method: str | None = None

    comparison_method: str | None = None

    repair_report_sha256: str

    original_geometry_sha256: str | None = None

    repaired_geometry_sha256: str | None = None

    original_validity_reason: str | None = None

    area_change_percent: float | None = None

    method_difference_percent: float | None = None

    maximum_bound_change_degrees: float | None = None

    screening_status: Literal["verified_repair"]

    original_archive_preserved: bool | None = None

    ground_truth_validated: bool | None = None


class BasinResponse(
    HydrologyResponseBase
):

    dataset_id: UUID

    level: BasinLevel

    basin_id: str

    pfaf_id: str

    next_downstream_id: str | None

    main_basin_id: str | None

    sub_basin_area_km2: float | None

    upstream_area_km2: float | None

    endorheic_indicator: int | None

    coastal_indicator: int | None

    intersection_area_m2: float

    field_coverage_percent: float

    geometry_repaired: bool

    geometry_repair: GeometryRepairResponse | None


class BasinLevelResponse(
    HydrologyResponseBase
):

    level: BasinLevel

    status: HydrologyStatus

    basin_count: int

    combined_coverage_percent: float | None

    combined_intersection_area_m2: float | None

    overlapping_basin_area_m2: float | None

    uncovered_field_area_m2: float | None

    dominant_basin_id: str | None

    basins: list[BasinResponse]


class BasinHierarchyResponse(
    HydrologyResponseBase
):

    child_level: Literal[8]

    child_basin_id: str

    child_pfaf_id: str

    parent_level: Literal[6]

    parent_basin_id: str | None

    expected_parent_pfaf_id: str

    status: Literal[
        "verified",
        "unverified",
        "ambiguous",
        "inconsistent",
    ]


class HydrologicalDatasetResponse(
    HydrologyResponseBase
):

    dataset_id: UUID

    dataset_name: str

    dataset_version: str

    region: str

    basin_level: BasinLevel

    archive_filename: str

    download_url: str

    archive_sha256: str

    expected_feature_count: int

    actual_feature_count: int

    license_name: str

    license_url: str

    license_status: Literal["permitted"]

    license_checked_at: datetime

    attribution: str

    validation_status: Literal["validated"]

    repaired_feature_count: int | None

    repair_report_sha256: str | None


class HydrologyResponse(
    HydrologyResponseBase
):

    field_id: UUID

    field_boundary_id: UUID

    boundary_version: int

    status: HydrologyStatus

    source_code: str

    region: str

    processing_version: str

    repository_version: str

    source_crs: str

    area_crs: str

    field_area_m2: float

    field_area_hectares: float

    area_tolerance_m2: float

    spatial_support: str | None = None

    levels: list[BasinLevelResponse]

    hierarchy: list[BasinHierarchyResponse]

    dataset_provenance: list[
        HydrologicalDatasetResponse
    ]

    quality_flags: list[str]

    interpretation_limitations: list[str]


LIMITATIONS = [
    (
        "HydroBASINS supplies historical, "
        "regional-scale watershed boundaries."
    ),
    (
        "Watershed intersection does not establish "
        "the amount of water available to a farm."
    ),
    (
        "Upstream and sub-basin areas are source "
        "attributes, not farm irrigation measurements."
    ),
    (
        "These results do not assess groundwater "
        "availability or predict flooding."
    ),
    (
        "Geometry repair screening confirms computational "
        "consistency, not independent ground-truth accuracy."
    ),
    (
        "Available datasets currently cover Asia "
        "at HydroBASINS levels 6 and 8."
    ),
]


@router.get(
    "",
    response_model=HydrologyResponse,
)
def get_hydrological_intelligence(
    field_id: UUID,
    response: Response,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
) -> HydrologyResponse:

    """Analyze the watershed context of an authorized field."""

    response.headers["Cache-Control"] = "no-store"

    try:

        boundary = session.get(
            FieldBoundary,
            boundary_id,
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=503,
            detail=(
                "Field boundary data is "
                "temporarily unavailable."
            ),
        ) from None

    if (
        boundary is None
        or boundary.field_id != field_id
    ):

        raise HTTPException(
            status_code=404,
            detail="Field boundary not found.",
        )

    try:

        geometry = validate_polygon(
            to_shape(boundary.geometry)
        )

    except (
        ValueError,
        TypeError,
        GEOSException,
    ):

        raise HTTPException(
            status_code=422,
            detail=(
                "Registered field geometry is not "
                "supported for hydrological analysis."
            ),
        ) from None

    try:

        result = analyze_registered_field(
            session,
            geometry,
            region="asia",
        )

        return HydrologyResponse(
            **result,
            field_id=boundary.field_id,
            field_boundary_id=boundary.id,
            boundary_version=boundary.version,
            interpretation_limitations=LIMITATIONS,
        )

    except (
        SQLAlchemyError,
        GEOSException,
        ValueError,
    ):

        raise HTTPException(
            status_code=503,
            detail=(
                "Hydrological data is "
                "temporarily unavailable."
            ),
        ) from None
