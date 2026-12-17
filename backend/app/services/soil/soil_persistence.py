"""
GeoFarmX SoilGrids persistence service.

Reuses existing acquisition, observation, source registry,
and content-addressed asset storage infrastructure.

The caller must authorize field access and manage
database commit and rollback.
"""

from base64 import b64encode
from dataclasses import asdict
from hashlib import sha256
from typing import Any
from uuid import UUID
import math

from pydantic import BaseModel

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.data_acquisition import (
    DataAcquisition,
)

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.soil.soilgrids_adapter import (
    DEPTH_INTERVALS,
    PROCESSING_VERSION,
    SOIL_PROPERTIES,
    TEXTURE_PROPERTIES,
    WCS_ENDPOINT,
    SoilAcquisitionBatch,
    SoilGridsAdapter,
    SoilGridsError,
    assess_texture,
    apply_coverage_quality_policy,
)


SOURCE_CODE = "soilgrids_global"


class SoilAssetDocument(BaseModel):

    schema_version: str = "soil-acquisition-v1"

    data: dict[str, Any]


def validate_batch(
    batch: SoilAcquisitionBatch,
) -> None:

    if batch.depth not in DEPTH_INTERVALS:

        raise SoilGridsError(
            "Unsupported acquired soil depth."
        )

    estimates = {
        estimate.code: estimate
        for estimate in batch.estimates
    }

    if (
        len(batch.estimates) != len(SOIL_PROPERTIES)
        or set(estimates) != set(SOIL_PROPERTIES)
    ):

        raise SoilGridsError(
            "Incomplete soil property estimates."
        )

    expected = set()

    for code in SOIL_PROPERTIES:

        statistics = {
            "Q0.05",
            "Q0.5",
            "Q0.95",
        }

        if code in TEXTURE_PROPERTIES:

            statistics.add("mean")

        for statistic in statistics:

            expected.add(
                (code, statistic)
            )

    samples = {
        (sample.property_code, sample.statistic): sample
        for sample in batch.rasters
    }

    if (
        len(batch.rasters) != len(expected)
        or set(samples) != expected
    ):

        raise SoilGridsError(
            "Incomplete soil raster acquisition."
        )

    for sample in batch.rasters:

        if sample.depth != batch.depth:

            raise SoilGridsError(
                "Soil raster depth mismatch."
            )

        if sha256(
            sample.payload
        ).hexdigest() != sample.checksum:

            raise SoilGridsError(
                "Soil raster checksum verification failed."
            )

    for code, estimate in estimates.items():

        definition = SOIL_PROPERTIES[code]

        primary = samples[
            (code, definition.primary_statistic)
        ]

        if (
            estimate.depth != batch.depth
            or estimate.unit != definition.canonical_unit
            or estimate.primary_statistic
            != definition.primary_statistic
            or estimate.primary_value
            != primary.normalized_value
        ):

            raise SoilGridsError(
                "Soil estimate provenance mismatch."
            )

        if (
            estimate.lower_quantile
            != samples[(code, "Q0.05")].normalized_value
            or estimate.median
            != samples[(code, "Q0.5")].normalized_value
            or estimate.upper_quantile
            != samples[(code, "Q0.95")].normalized_value
        ):

            raise SoilGridsError(
                "Soil quantile provenance mismatch."
            )

        if code in TEXTURE_PROPERTIES:

            if estimate.mean != samples[
                (code, "mean")
            ].normalized_value:

                raise SoilGridsError(
                    "Texture mean provenance mismatch."
                )

        for value in (
            estimate.primary_value,
            estimate.median,
            estimate.mean,
            estimate.lower_quantile,
            estimate.upper_quantile,
        ):

            if value is not None and not math.isfinite(value):

                raise SoilGridsError(
                    "Nonfinite soil estimate."
                )

    total, valid = assess_texture(
        estimates["sand"].primary_value,
        estimates["silt"].primary_value,
        estimates["clay"].primary_value,
    )

    if (
        total != batch.texture_total
        or valid != batch.texture_composition_valid
    ):

        raise SoilGridsError(
            "Texture composition metadata mismatch."
        )


def build_soil_asset(
    batch: SoilAcquisitionBatch,
) -> SoilAssetDocument:

    validate_batch(batch)

    raster_assets = []

    for raster in batch.rasters:

        metadata = asdict(raster)

        original_bytes = metadata.pop(
            "payload"
        )

        metadata["payload_base64"] = (
            b64encode(original_bytes)
            .decode("ascii")
        )

        metadata["media_type"] = (
            "image/tiff"
        )

        raster_assets.append(metadata)

    return SoilAssetDocument(
        data={
            "source_code": SOURCE_CODE,
            "provider": "ISRIC SoilGrids",
            "license": "CC BY 4.0",
            "depth": batch.depth,
            "depth_interval_cm": list(
                DEPTH_INTERVALS[batch.depth]
            ),
            "latitude": batch.latitude,
            "longitude": batch.longitude,
            "coordinate_crs": "EPSG:4326",
            "acquired_at": batch.acquired_at,
            "spatial_support": batch.spatial_support,
            "evidence_type": batch.evidence_type,
            "temporal_kind": batch.temporal_kind,
            "processing_version": PROCESSING_VERSION,
            "texture_total": batch.texture_total,
            "texture_composition_valid": (
                batch.texture_composition_valid
            ),
            "estimates": [
                asdict(estimate)
                for estimate in batch.estimates
            ],
            "rasters": raster_assets,
        }
    )


class SoilPersistenceService:

    def __init__(
        self,
        session: Session,
        adapter: SoilGridsAdapter,
        asset_store: AcquisitionAssetStore,
    ) -> None:

        self.session = session

        self.adapter = adapter

        self.asset_store = asset_store

        self.repository = (
            SourceRegistryRepository(session)
        )


    def _database_time(self):

        return self.session.scalar(
            select(func.clock_timestamp())
        )


    def _get_boundary_point(
        self,
        boundary_id: UUID,
    ):

        row = self.session.execute(
            text("""
                SELECT
                    ST_Y(
                        ST_PointOnSurface(geometry)
                    ) AS latitude,

                    ST_X(
                        ST_PointOnSurface(geometry)
                    ) AS longitude

                FROM field_boundaries

                WHERE id = :boundary_id

                  AND ST_SRID(geometry) = 4326

                  AND ST_IsValid(geometry)

                  AND NOT ST_IsEmpty(geometry)
            """),
            {
                "boundary_id": boundary_id,
            },
        ).mappings().one_or_none()

        if row is None:

            raise SoilGridsError(
                "Valid field boundary not found."
            )

        return row


    def acquire(
        self,
        *,
        boundary_id: UUID,
        depth: str = "0-5cm",
        coordinate_sharing_confirmed: bool = False,
    ) -> DataAcquisition:

        if coordinate_sharing_confirmed is not True:

            raise SoilGridsError(
                "Coordinate sharing confirmation required."
            )

        if depth not in DEPTH_INTERVALS:

            raise SoilGridsError(
                "Unsupported soil depth."
            )

        source = self.repository.get_by_code(
            SOURCE_CODE,
            for_update=True,
        )

        if source is None:

            raise SoilGridsError(
                "SoilGrids source is not registered."
            )

        if (
            not source.is_enabled
            or source.access_status != "available"
            or source.license_status != "permitted"
            or source.license_checked_at is None
            or source.license_identifier not in {
                "CC BY 4.0",
                "CC-BY-4.0",
            }
            or source.access_method != "wcs"
            or source.endpoint_url != WCS_ENDPOINT
            or source.category != "soil"
            or source.coverage_scope != "global"
        ):

            raise SoilGridsError(
                "SoilGrids source is not eligible."
            )

        variables = {
            variable.code: variable
            for variable in
            self.repository.list_variables(source.id)
        }

        for code, definition in SOIL_PROPERTIES.items():

            variable = variables.get(code)

            if (
                variable is None
                or not variable.is_enabled
                or variable.data_kind != "numeric"
                or variable.evidence_type != "model_prediction"
            ):

                raise SoilGridsError(
                    f"Ineligible soil variable: {code}."
                )

            if variable.native_unit != definition.native_unit:

                raise SoilGridsError(
                    f"Native soil unit mismatch: {code}."
                )

            if variable.canonical_unit not in {
                None,
                definition.canonical_unit,
            }:

                raise SoilGridsError(
                    f"Canonical soil unit mismatch: {code}."
                )

        point = self._get_boundary_point(
            boundary_id
        )

        acquisition = DataAcquisition(
            source_id=source.id,
            field_boundary_id=boundary_id,
            status="queued",
            request_parameters={
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "coordinate_crs": "EPSG:4326",
                "depth": depth,
                "coordinate_sharing_confirmed": True,
                "properties": list(SOIL_PROPERTIES),
            },
            source_code_snapshot=source.code,
            provider_snapshot=source.provider,
            dataset_version_snapshot=source.dataset_version,
            license_identifier_snapshot=source.license_identifier,
            attribution_snapshot=source.attribution,
        )

        self.session.add(acquisition)

        self.session.flush()

        acquisition.status = "running"

        acquisition.started_at = (
            self._database_time()
        )

        self.session.flush()

        try:

            batch = self.adapter.fetch_depth(
                latitude=point["latitude"],
                longitude=point["longitude"],
                depth=depth,
                coordinate_sharing_confirmed=True,
            )

            if (
                batch.depth != depth
                or batch.latitude != point["latitude"]
                or batch.longitude != point["longitude"]
            ):

                raise SoilGridsError(
                    "Acquired soil batch does not match request."
                )

            validate_batch(batch)

            batch = apply_coverage_quality_policy(batch)

            document = build_soil_asset(
                batch
            )

        except SoilGridsError:

            acquisition.status = "failed"

            acquisition.error_code = (
                "soilgrids_acquisition_failure"
            )

            acquisition.error_message = (
                "Soil acquisition or validation failed."
            )

            acquisition.finished_at = (
                self._database_time()
            )

            self.session.flush()

            return acquisition

        asset = self.asset_store.save(
            document
        )

        acquisition.asset_reference = (
            asset.reference
        )

        acquisition.payload_sha256 = (
            asset.sha256
        )

        raster_index = {
            (raster.property_code, raster.statistic): raster
            for raster in batch.rasters
        }

        observations = []

        for estimate in batch.estimates:

            variable = variables[
                estimate.code
            ]

            definition = SOIL_PROPERTIES[
                estimate.code
            ]

            primary = raster_index[
                (
                    estimate.code,
                    estimate.primary_statistic,
                )
            ]

            flags = list(
                estimate.quality_flags
            )

            if (
                estimate.code in TEXTURE_PROPERTIES
                and not batch.texture_composition_valid
            ):

                flags.append(
                    "texture_composition_inconsistent"
                )

            if primary.value_status != "present":

                flags.append(
                    "soil_value_unavailable"
                )

            interval_valid = (
                estimate.lower_quantile is not None
                and estimate.median is not None
                and estimate.upper_quantile is not None
                and estimate.lower_quantile
                <= estimate.median
                <= estimate.upper_quantile
            )

            if not interval_valid:

                flags.append(
                    "prediction_interval_requires_review"
                )

            property_rasters = [
                {
                    "coverage_id": raster.coverage_id,
                    "statistic": raster.statistic,
                    "sha256": raster.checksum,
                    "native_value": raster.native_value,
                    "normalized_value": raster.normalized_value,
                    "value_status": raster.value_status,
                }
                for raster in batch.rasters
                if raster.property_code == estimate.code
            ]

            observation = EnvironmentalObservation(
                field_boundary_id=boundary_id,
                source_id=source.id,
                source_variable_id=variable.id,
                acquisition_id=acquisition.id,
                variable_code_snapshot=variable.code,
                data_kind="numeric",
                numeric_value=estimate.primary_value,
                text_value=None,
                native_unit=definition.native_unit,
                unit=definition.canonical_unit,
                value_status=primary.value_status,
                missing_reason=primary.missing_reason,
                evidence_type="model_prediction",
                temporal_kind="static",
                valid_from=None,
                valid_to=None,
                issued_at=None,
                spatial_resolution_m=primary.resolution_m,
                native_spatial_resolution="250 m",
                source_crs="ISRIC Homolosine 152160",
                spatial_support="grid_cell",
                aggregation_method="representative_point_grid_cell",
                quality_status=(
                    "poor"
                    if primary.value_status != "present"
                    else "warning"
                ),
                quality_flags=sorted(set(flags)),
                uncertainty_note=(
                    "Model-derived grid cell estimate. "
                    "Not a direct soil measurement or "
                    "whole-field polygon average. "
                    "Prediction quantiles are retained "
                    "when available."
                ),
                processing_version=PROCESSING_VERSION,
                processing_metadata={
                    "depth": batch.depth,
                    "depth_top_cm": DEPTH_INTERVALS[depth][0],
                    "depth_bottom_cm": DEPTH_INTERVALS[depth][1],
                    "primary_statistic": estimate.primary_statistic,
                    "median": estimate.median,
                    "mean": estimate.mean,
                    "lower_quantile": estimate.lower_quantile,
                    "upper_quantile": estimate.upper_quantile,
                    "interval_valid": interval_valid,
                    "prediction_interval_type": (
                        "marginal_prediction_quantiles"
                    ),
                    "native_value": primary.native_value,
                    "conversion_factor": definition.conversion_factor,
                    "texture_total": batch.texture_total,
                    "texture_composition_valid": (
                        batch.texture_composition_valid
                    ),
                    "acquired_at": batch.acquired_at.isoformat(),
                    "requested_latitude": batch.latitude,
                    "requested_longitude": batch.longitude,
                    "coordinate_crs": "EPSG:4326",
                    "raster_crs_wkt": primary.raster_crs_wkt,
                    "raster_affine": list(
                        primary.affine_transform
                    ),
                    "sample_row": primary.sample_row,
                    "sample_column": primary.sample_column,
                    "raster_assets": property_rasters,
                    "asset_sha256": asset.sha256,
                    "asset_reference": asset.reference,
                },
            )

            observations.append(
                observation
            )

        self.session.add_all(
            observations
        )

        acquisition.status = (
            "succeeded"
            if any(
                item.primary_value is not None
                for item in batch.estimates
            )
            else "no_data"
        )

        acquisition.finished_at = (
            self._database_time()
        )

        self.session.flush()

        return acquisition
