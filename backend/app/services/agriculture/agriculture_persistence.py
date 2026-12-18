"""Governed persistence of GAEZ agricultural intelligence."""

import hashlib
import logging
import math

from datetime import datetime, timezone

import shapely

from pyproj import Transformer

from sqlalchemy import func, select, text

from app.models.data_acquisition import DataAcquisition
from app.models.data_source import DataSource
from app.models.source_variable import SourceVariable
from app.models.environmental_observation import EnvironmentalObservation

from .gaez_adapter import (
    ADAPTER_VERSION,
    PERIODS,
    MANAGEMENT,
    analyze_remote_gaez,
    validate_scenario,
    validate_field,
)

from .agriculture_asset_store import AgricultureAssetStore


logger = logging.getLogger(__name__)

SOURCE_CODE = "fao_gaez_v5"

VARIABLE_CODE = "gaez_suitability_index"

PROCESSING_VERSION = "gaez_processing_v1"

MINIMUM_VALID_FRACTION = 0.8


class AgriculturePersistenceError(RuntimeError):
    """Agricultural persistence or governance violation."""


def require(condition, message):

    if not condition:

        raise AgriculturePersistenceError(message)


def historical_interval(period):

    first_year, last_year = map(
        int,
        PERIODS[period].split("-"),
    )

    return (
        datetime(
            first_year, 1, 1,
            tzinfo=timezone.utc,
        ),
        datetime(
            last_year, 12, 31,
            23, 59, 59, 999999,
            tzinfo=timezone.utc,
        ),
    )


def calculate_field_area(geometry):

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:6933",
        always_xy=True,
    )

    projected = shapely.transform(
        geometry,
        transformer.transform,
        interleaved=False,
    )

    return float(projected.area)


class AgriculturePersistenceService:

    def __init__(
        self,
        session,
        asset_store: AgricultureAssetStore,
        adapter=analyze_remote_gaez,
    ):

        self.session = session
        self.asset_store = asset_store
        self.adapter = adapter


    def _now(self):

        return self.session.scalar(
            select(func.clock_timestamp())
        )


    def _resolve_boundary(
        self,
        owner_id,
        farm_id,
        field_id,
        boundary_id,
    ):

        row = self.session.execute(

            text("""
                SELECT
                    b.id,
                    b.version,
                    ST_AsEWKB(b.geometry) AS geometry_bytes

                FROM field_boundaries AS b

                JOIN fields AS f
                    ON f.id = b.field_id

                JOIN farms AS fa
                    ON fa.id = f.farm_id

                WHERE b.id = :boundary_id
                  AND f.id = :field_id
                  AND fa.id = :farm_id
                  AND fa.owner_id = :owner_id
                  AND f.is_active = TRUE
                  AND fa.is_active = TRUE
                  AND ST_SRID(b.geometry) = 4326
                  AND ST_IsValid(b.geometry)
                  AND NOT ST_IsEmpty(b.geometry)

                FOR SHARE OF b, f, fa
            """),

            {
                "owner_id": owner_id,
                "farm_id": farm_id,
                "field_id": field_id,
                "boundary_id": boundary_id,
            },

        ).mappings().one_or_none()

        require(
            row is not None,
            "Authorized field boundary not found.",
        )

        geometry_bytes = bytes(
            row["geometry_bytes"]
        )

        geometry = shapely.from_wkb(
            geometry_bytes
        )

        validate_field(geometry)

        field_area = calculate_field_area(
            geometry
        )

        require(
            math.isfinite(field_area)
            and field_area > 0,
            "Invalid projected field area.",
        )

        return {
            "id": row["id"],
            "version": row["version"],
            "geometry": geometry,
            "geometry_sha256": hashlib.sha256(
                geometry_bytes
            ).hexdigest(),
            "field_area_m2": field_area,
        }


    def _eligible_source(self):

        source = self.session.scalar(

            select(DataSource)

            .where(
                DataSource.code == SOURCE_CODE
            )

            .with_for_update(read=True)

        )

        require(
            source is not None,
            "GAEZ source has not been registered.",
        )

        require(
            source.is_enabled is True,
            "GAEZ source is not enabled.",
        )

        require(
            source.access_status == "available",
            "GAEZ source access is not verified.",
        )

        require(
            source.license_status == "permitted",
            "GAEZ source licence is not permitted.",
        )

        require(
            source.license_checked_at is not None,
            "GAEZ licence review is missing.",
        )

        require(
            source.license_identifier in (
                "CC-BY-4.0",
                "CC BY 4.0",
            ),
            "Unexpected GAEZ licence.",
        )

        require(
            source.dataset_version == "5",
            "Unexpected GAEZ dataset version.",
        )

        require(
            source.category == "crop"
            and source.coverage_scope == "global"
            and source.access_method == "download",
            "Unexpected GAEZ registry configuration.",
        )

        require(
            bool(source.attribution)
            and bool(source.attribution.strip()),
            "GAEZ attribution is missing.",
        )

        return source


    def _eligible_variable(self, source):

        variable = self.session.scalar(

            select(SourceVariable)

            .where(
                SourceVariable.source_id == source.id,
                SourceVariable.code == VARIABLE_CODE,
            )

            .with_for_update(read=True)

        )

        require(
            variable is not None,
            "GAEZ suitability variable is not registered.",
        )

        require(
            variable.is_enabled is True,
            "GAEZ suitability variable is disabled.",
        )

        require(
            variable.data_kind == "numeric"
            and variable.evidence_type == "derived_indicator"
            and variable.native_unit == "1"
            and variable.canonical_unit == "1",
            "Unexpected GAEZ variable configuration.",
        )

        return variable


    def _fail(
        self,
        acquisition,
        error_code,
        message,
    ):

        acquisition.status = "failed"

        acquisition.error_code = error_code

        acquisition.error_message = message

        acquisition.finished_at = self._now()

        self.session.flush()

        return acquisition


    def _validate_result(
        self,
        result,
        boundary,
        crop,
        period,
        management,
    ):

        provenance = result["provenance"]

        analysis = result["analysis"]

        expected = {
            "source_code": SOURCE_CODE,
            "dataset_version": "GAEZ v5",
            "adapter_version": ADAPTER_VERSION,
            "crop_code": crop,
            "reference_period": PERIODS[period],
            "management": MANAGEMENT[management],
            "climate_model": "AgERA5",
            "scenario": "historical",
            "native_crs": "EPSG:4326",
            "area_crs": "EPSG:6933",
        }

        for key, value in expected.items():

            require(
                provenance.get(key) == value,
                f"GAEZ provenance mismatch: {key}.",
            )

        require(
            provenance.get(
                "source_generation_pinned"
            ) is True,
            "Source raster generation is not pinned.",
        )

        require(
            provenance.get(
                "full_source_checksum_verified"
            ) is False,
            "Unexpected source checksum verification state.",
        )

        require(
            analysis["processing_version"]
            == PROCESSING_VERSION,
            "Unexpected processing version.",
        )

        require(
            math.isclose(
                analysis["field_area_m2"],
                boundary["field_area_m2"],
                rel_tol=0.000001,
                abs_tol=0.01,
            ),
            "GAEZ result field area mismatch.",
        )

        require(
            analysis["minimum_valid_fraction"]
            == MINIMUM_VALID_FRACTION,
            "Unexpected quality threshold.",
        )

        fraction = analysis["valid_area_fraction"]

        require(
            math.isfinite(fraction)
            and 0 <= fraction <= 1,
            "Invalid area coverage fraction.",
        )

        publishable = analysis["publishable"]

        require(
            isinstance(publishable, bool),
            "Invalid publication status.",
        )

        if publishable:

            require(
                analysis["status"] == "succeeded",
                "Unexpected publishable analysis status.",
            )

            require(
                fraction >= MINIMUM_VALID_FRACTION,
                "Insufficient usable field coverage.",
            )

            value = analysis["summary"][
                "weighted_index_0_100"
            ]

            require(
                not isinstance(value, bool)
                and math.isfinite(value)
                and 0 <= value <= 100,
                "Invalid suitability index.",
            )

        return analysis, provenance


    def acquire(
        self,
        *,
        owner_id,
        farm_id,
        field_id,
        boundary_id,
        crop,
        period,
        management,
        coordinate_sharing_confirmed=False,
    ):

        require(
            self.session.in_transaction(),
            "An active database transaction is required.",
        )

        require(
            coordinate_sharing_confirmed is True,
            "External agricultural data access requires consent.",
        )

        validate_scenario(
            crop,
            period,
            management,
        )

        boundary = self._resolve_boundary(
            owner_id,
            farm_id,
            field_id,
            boundary_id,
        )

        source = self._eligible_source()

        variable = self._eligible_variable(
            source
        )

        start_at, end_at = historical_interval(
            period
        )

        acquisition = DataAcquisition(

            source_id=source.id,

            field_boundary_id=boundary["id"],

            status="queued",

            requested_start_at=start_at,

            requested_end_at=end_at,

            source_code_snapshot=source.code,

            provider_snapshot=source.provider,

            dataset_version_snapshot=source.dataset_version,

            license_identifier_snapshot=source.license_identifier,

            attribution_snapshot=source.attribution,

            request_parameters={
                "crop_code": crop,
                "period_code": period,
                "reference_period": PERIODS[period],
                "management_code": management,
                "management": MANAGEMENT[management],
                "climate_model": "AgERA5",
                "scenario": "historical",
                "boundary_version": boundary["version"],
                "geometry_sha256": boundary[
                    "geometry_sha256"
                ],
                "coordinate_sharing_confirmed": True,
            },

        )

        self.session.add(acquisition)

        self.session.flush()

        acquisition.status = "running"

        acquisition.started_at = self._now()

        self.session.flush()

        try:

            result = self.adapter(
                boundary["geometry"],
                crop,
                period,
                management,
                coordinate_sharing_confirmed=True,
            )

        except Exception as error:

            logger.error(
                "GAEZ retrieval failed: %s",
                type(error).__name__,
            )

            return self._fail(
                acquisition,
                "gaez_retrieval_failure",
                "Agricultural raster retrieval failed.",
            )

        try:

            analysis, provenance = self._validate_result(
                result,
                boundary,
                crop,
                period,
                management,
            )

            asset = self.asset_store.save(
                result,
                boundary["id"],
            )

            verified = self.asset_store.load(
                asset["asset_reference"]
            )

            require(
                verified["field_boundary_id"]
                == str(boundary["id"]),
                "Manifest boundary mismatch.",
            )

            require(
                verified["acquisition"] == result,
                "Stored agricultural evidence mismatch.",
            )

        except Exception as error:

            logger.error(
                "GAEZ asset validation failed: %s",
                type(error).__name__,
            )

            return self._fail(
                acquisition,
                "gaez_asset_failure",
                "Agricultural evidence validation failed.",
            )

        publishable = analysis["publishable"]

        value = (
            float(
                analysis["summary"][
                    "weighted_index_0_100"
                ]
            )
            if publishable
            else None
        )

        flags = set(
            analysis["quality_flags"]
        )

        flags.update([
            "regional_model_estimate",
            "historical_reference_period",
            "not_direct_field_measurement",
            "not_crop_recommendation",
            "source_generation_pinned",
            "full_source_checksum_not_verified",
        ])

        acquisition.asset_reference = asset[
            "asset_reference"
        ]

        acquisition.payload_sha256 = asset[
            "payload_sha256"
        ]

        observation = EnvironmentalObservation(

            field_boundary_id=boundary["id"],

            source_id=source.id,

            source_variable_id=variable.id,

            acquisition_id=acquisition.id,

            variable_code_snapshot=variable.code,

            data_kind="numeric",

            numeric_value=value,

            text_value=None,

            native_unit="1",

            unit="1",

            value_status=(
                "present"
                if publishable
                else "missing"
            ),

            missing_reason=(
                None
                if publishable
                else (
                    "Suitability index withheld "
                    "because of unavailable or "
                    "insufficient quality evidence."
                )
            ),

            evidence_type="derived_indicator",

            temporal_kind="observation",

            valid_from=start_at,

            valid_to=end_at,

            issued_at=None,

            spatial_resolution_m=None,

            native_spatial_resolution="30 arc seconds",

            source_crs="EPSG:4326",

            spatial_support="field_aggregate",

            aggregation_method=(
                "intersection_area_weighted_mean"
            ),

            quality_status=(
                "warning"
                if publishable
                else "poor"
            ),

            quality_flags=sorted(flags),

            valid_pixel_fraction=None,

            uncertainty_note=(
                "Regional agro-ecological model estimate "
                "at approximately 1 km resolution. "
                "This is not a measured farm property, "
                "yield forecast or crop recommendation."
            ),

            processing_version=PROCESSING_VERSION,

            processing_metadata={

                "crop_code": crop,

                "reference_period": PERIODS[period],

                "management": MANAGEMENT[management],

                "climate_model": provenance["climate_model"],

                "scenario": provenance["scenario"],

                "analysis_status": analysis["status"],

                "publishable": publishable,

                "native_index_range": [0, 10000],

                "canonical_index_range": [0, 100],

                "native_to_canonical_factor": 0.01,

                "field_area_m2": analysis["field_area_m2"],

                "native_cell_count": analysis[
                    "native_cell_count"
                ],

                "valid_cell_count": analysis[
                    "valid_cell_count"
                ],

                "valid_area_fraction": analysis[
                    "valid_area_fraction"
                ],

                "minimum_valid_fraction": analysis[
                    "minimum_valid_fraction"
                ],

                "class_distribution": analysis[
                    "class_distribution"
                ],

                "summary": (
                    analysis["summary"]
                    if publishable
                    else None
                ),

                "geometry_sha256": boundary[
                    "geometry_sha256"
                ],

                "adapter_version": ADAPTER_VERSION,

                "source_generation_pinned": True,

                "full_source_checksum_verified": False,

                "decision_readiness_assessed": False,

            },

        )

        self.session.add(observation)

        acquisition.status = (
            "succeeded"
            if publishable
            else "no_data"
        )

        acquisition.finished_at = self._now()

        self.session.flush()

        return acquisition
