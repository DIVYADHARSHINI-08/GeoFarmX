"""
GeoFarmX Satellite Intelligence persistence service.

The caller is responsible for field ownership authorization
and transaction commit or rollback.
"""

import hashlib
import json
import logging
import math

from datetime import date, datetime, timezone
from uuid import UUID

import numpy as np

from pydantic import BaseModel

from sqlalchemy import select, func, text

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

from app.services.satellite.satellite_asset_store import (
    SatelliteAssetStore,
)


SOURCE_CODE = "sentinel2_l2a"

COLLECTION = "sentinel-2-c1-l2a"

SATELLITE_ENDPOINT = (
    "https://earth-search.aws.element84.com/v1"
)

PROCESSING_VERSION = "ndvi_processing_v1"

ADAPTER_VERSION = "sentinel2_collection1_v1"

MINIMUM_VALID_FRACTION = 0.8

MINIMUM_VALID_PIXELS = 9

NDVI_STATISTICS = (
    "minimum",
    "maximum",
    "mean",
    "median",
    "standard_deviation",
    "p10",
    "p90",
)

logger = logging.getLogger(__name__)


class SatellitePersistenceError(RuntimeError):
    """Satellite persistence validation failure."""


class SatelliteAssetDocument(BaseModel):

    schema_version: str = "satellite-acquisition-v1"

    data: dict


def validate_requested_dates(
    start_date,
    end_date,
):

    try:

        start = date.fromisoformat(start_date)

        end = date.fromisoformat(end_date)

    except (TypeError, ValueError) as exc:

        raise SatellitePersistenceError(
            "Satellite dates must use YYYY-MM-DD."
        ) from exc

    if end < start:

        raise SatellitePersistenceError(
            "Satellite date range is reversed."
        )

    if (end - start).days > 90:

        raise SatellitePersistenceError(
            "Satellite date range exceeds 90 days."
        )

    return start, end


def parse_acquisition_time(value):

    try:

        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except (
        AttributeError,
        TypeError,
        ValueError,
    ) as exc:

        raise SatellitePersistenceError(
            "Invalid satellite acquisition time."
        ) from exc

    if timestamp.tzinfo is None:

        raise SatellitePersistenceError(
            "Satellite acquisition timezone is missing."
        )

    return timestamp.astimezone(
        timezone.utc
    )


def validate_analysis(result):

    analysis = result["analysis"]

    provenance = result["provenance"]

    scene = result["scene"]

    if (
        analysis.get("source_code") != SOURCE_CODE
        or analysis.get("collection") != COLLECTION
        or analysis.get("processing_version")
        != PROCESSING_VERSION
        or analysis.get("adapter_version")
        != ADAPTER_VERSION
    ):

        raise SatellitePersistenceError(
            "Unexpected satellite source or processing version."
        )

    scene_id = analysis.get("scene_id")

    if (
        not scene_id
        or scene.get("id") != scene_id
        or scene.get("collection") != COLLECTION
        or provenance.get("scene_id") != scene_id
        or provenance.get("collection") != COLLECTION
        or provenance.get("endpoint") != SATELLITE_ENDPOINT
        or not provenance.get("attribution")
    ):

        raise SatellitePersistenceError(
            "Satellite scene provenance mismatch."
        )

    timestamp = parse_acquisition_time(
        analysis["acquisition_time"]
    )

    if timestamp != parse_acquisition_time(
        provenance["acquisition_time"]
    ):

        raise SatellitePersistenceError(
            "Satellite acquisition time mismatch."
        )

    scene_time = scene.get(
        "properties",
        {},
    ).get("datetime")

    if scene_time is not None:

        if timestamp != parse_acquisition_time(
            scene_time
        ):

            raise SatellitePersistenceError(
                "STAC scene acquisition time mismatch."
            )

    selected = analysis["selected_pixel_count"]

    valid = analysis["valid_pixel_count"]

    excluded = analysis["excluded_pixel_count"]

    for value in (
        selected,
        valid,
        excluded,
    ):

        if (
            type(value) is not int
            or value < 0
        ):

            raise SatellitePersistenceError(
                "Invalid satellite pixel count."
            )

    if (
        valid > selected
        or excluded != selected - valid
    ):

        raise SatellitePersistenceError(
            "Inconsistent satellite pixel counts."
        )

    fraction = analysis["valid_pixel_fraction"]

    if selected:

        if (
            fraction is None
            or not math.isfinite(fraction)
            or not math.isclose(
                fraction,
                valid / selected,
                rel_tol=1e-12,
                abs_tol=1e-12,
            )
        ):

            raise SatellitePersistenceError(
                "Inconsistent valid pixel fraction."
            )

    elif fraction not in (None, 0.0):

        raise SatellitePersistenceError(
            "Invalid empty-field pixel fraction."
        )

    threshold = analysis["minimum_valid_fraction"]

    minimum_pixels = analysis["minimum_valid_pixels"]

    if (
        not math.isfinite(threshold)
        or not MINIMUM_VALID_FRACTION <= threshold <= 1
        or type(minimum_pixels) is not int
        or minimum_pixels < MINIMUM_VALID_PIXELS
    ):

        raise SatellitePersistenceError(
            "Satellite quality thresholds are insufficient."
        )

    publishable = analysis["publishable"]

    if type(publishable) is not bool:

        raise SatellitePersistenceError(
            "Invalid NDVI publication status."
        )

    expected_publication = (
        selected > 0
        and valid >= minimum_pixels
        and fraction is not None
        and fraction >= threshold
    )

    if publishable != expected_publication:

        raise SatellitePersistenceError(
            "NDVI publication decision is inconsistent."
        )

    status = analysis["status"]

    if status not in (
        "succeeded",
        "no_data",
        "insufficient_coverage",
    ):

        raise SatellitePersistenceError(
            "Unknown satellite analysis status."
        )

    if publishable != (status == "succeeded"):

        raise SatellitePersistenceError(
            "Satellite status and publication decision disagree."
        )

    if (
        analysis.get("spatial_resolution_m") != 10
        or analysis.get("classification_resolution_m") != 20
        or analysis.get("scl_resampling") != "nearest"
        or analysis.get("pixel_selection")
        != "strict_interior_center"
        or analysis.get("accepted_scl_classes") != [4, 5]
    ):

        raise SatellitePersistenceError(
            "Unexpected satellite spatial processing configuration."
        )

    if not isinstance(
        analysis.get("quality_flags"),
        list,
    ):

        raise SatellitePersistenceError(
            "Invalid satellite quality flags."
        )

    if not all(
        isinstance(flag, str)
        for flag in analysis["quality_flags"]
    ):

        raise SatellitePersistenceError(
            "Invalid satellite quality flag."
        )

    summary = analysis.get("summary")

    if publishable:

        if not isinstance(summary, dict):

            raise SatellitePersistenceError(
                "Publishable NDVI summary is missing."
            )

        for name in NDVI_STATISTICS:

            value = summary.get(name)

            if value is None or not math.isfinite(value):

                raise SatellitePersistenceError(
                    f"Invalid NDVI statistic: {name}."
                )

        if not (
            -1
            <= summary["minimum"]
            <= summary["mean"]
            <= summary["maximum"]
            <= 1
        ):

            raise SatellitePersistenceError(
                "Inconsistent NDVI statistics."
            )

        if not (
            summary["minimum"]
            <= summary["p10"]
            <= summary["median"]
            <= summary["p90"]
            <= summary["maximum"]
        ):

            raise SatellitePersistenceError(
                "Inconsistent NDVI quantiles."
            )

        if summary["standard_deviation"] < 0:

            raise SatellitePersistenceError(
                "Invalid NDVI standard deviation."
            )

        ndvi = np.asarray(
            result["ndvi"],
            dtype=np.float64,
        )

        finite = ndvi[
            np.isfinite(ndvi)
        ]

        if finite.size != valid:

            raise SatellitePersistenceError(
                "NDVI raster valid pixel count mismatch."
            )

        computed = {
            "minimum": float(finite.min()),
            "maximum": float(finite.max()),
            "mean": float(finite.mean()),
            "median": float(np.median(finite)),
            "standard_deviation": float(
                finite.std()
            ),
            "p10": float(
                np.percentile(finite, 10)
            ),
            "p90": float(
                np.percentile(finite, 90)
            ),
        }

        for name, value in computed.items():

            if not math.isclose(
                value,
                summary[name],
                rel_tol=1e-9,
                abs_tol=1e-9,
            ):

                raise SatellitePersistenceError(
                    f"NDVI raster statistic mismatch: {name}."
                )

    elif summary is not None:

        if (
            not isinstance(summary, dict)
            or any(
                value is not None
                for value in summary.values()
            )
        ):

            raise SatellitePersistenceError(
                "Nonpublishable NDVI summary must be withheld."
            )

    return timestamp


class SatellitePersistenceService:

    def __init__(
        self,
        session,
        adapter,
        asset_store: AcquisitionAssetStore,
        satellite_store: SatelliteAssetStore,
    ):

        self.session = session

        self.adapter = adapter

        self.asset_store = asset_store

        self.satellite_store = satellite_store

        self.repository = SourceRegistryRepository(
            session
        )

        if (
            self.asset_store.root.resolve()
            != self.satellite_store.root.resolve()
        ):

            raise SatellitePersistenceError(
                "Satellite stores must share the same asset root."
            )

    def _now(self):

        return self.session.scalar(
            select(func.clock_timestamp())
        )

    def _get_geometry(self, boundary_id):

        geometry = self.session.scalar(
            text("""
                SELECT ST_AsGeoJSON(
                    geometry,
                    15
                )
                FROM field_boundaries
                WHERE id = :boundary_id
                  AND ST_SRID(geometry) = 4326
                  AND ST_IsValid(geometry)
                  AND NOT ST_IsEmpty(geometry)
            """),
            {
                "boundary_id": boundary_id,
            },
        )

        if geometry is None:

            raise SatellitePersistenceError(
                "Valid field boundary not found."
            )

        return json.loads(geometry)

    def _eligible_source(self):

        source = self.repository.get_by_code(
            SOURCE_CODE,
            for_update=True,
        )

        if (
            source is None
            or not source.is_enabled
            or source.access_status != "available"
            or source.license_status != "permitted"
            or not source.license_identifier
            or source.license_checked_at is None
            or not source.attribution
            or source.category != "satellite"
            or source.access_method != "stac"
            or source.coverage_scope != "global"
            or source.dataset_version != COLLECTION
            or source.endpoint_url != SATELLITE_ENDPOINT
        ):

            raise SatellitePersistenceError(
                "Sentinel-2 Collection 1 source is not eligible."
            )

        return source

    def _eligible_variable(self, source):

        variables = {
            item.code: item
            for item in self.repository.list_variables(
                source.id
            )
        }

        variable = variables.get("ndvi")

        if (
            variable is None
            or not variable.is_enabled
            or variable.data_kind != "numeric"
            or variable.evidence_type != "derived_indicator"
            or variable.native_unit != "1"
            or variable.canonical_unit != "1"
        ):

            raise SatellitePersistenceError(
                "Registered NDVI variable is not eligible."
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

    def acquire(
        self,
        *,
        boundary_id: UUID,
        start_date: str,
        end_date: str,
        coordinate_sharing_confirmed: bool = False,
    ):

        if coordinate_sharing_confirmed is not True:

            raise SatellitePersistenceError(
                "Field location sharing confirmation required."
            )

        start, end = validate_requested_dates(
            start_date,
            end_date,
        )

        source = self._eligible_source()

        variable = self._eligible_variable(
            source
        )

        geometry = self._get_geometry(
            boundary_id
        )

        geometry_checksum = hashlib.sha256(
            json.dumps(
                geometry,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        acquisition = DataAcquisition(
            source_id=source.id,
            field_boundary_id=boundary_id,
            status="queued",
            source_code_snapshot=source.code,
            provider_snapshot=source.provider,
            dataset_version_snapshot=source.dataset_version,
            license_identifier_snapshot=source.license_identifier,
            attribution_snapshot=source.attribution,
            request_parameters={
                "boundary_id": str(boundary_id),
                "geometry_sha256": geometry_checksum,
                "coordinate_sharing_confirmed": True,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "collection": COLLECTION,
                "variables": ["ndvi"],
            },
        )

        self.session.add(acquisition)

        self.session.flush()

        acquisition.status = "running"

        acquisition.started_at = self._now()

        self.session.flush()

        try:

            result = self.adapter.fetch_field(
                geometry,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
                coordinate_sharing_confirmed=True,
            )

        except Exception as exc:

            logger.error(
                "Satellite retrieval failed: %s",
                type(exc).__name__,
            )

            return self._fail(
                acquisition,
                "satellite_acquisition_failure",
                "Satellite scene retrieval failed.",
            )

        try:

            timestamp = validate_analysis(
                result
            )

            if not (
                start <= timestamp.date() <= end
            ):

                raise SatellitePersistenceError(
                    "Satellite scene is outside the requested dates."
                )

            manifest = self.satellite_store.save_result(
                result
            )

            document = SatelliteAssetDocument(
                data={
                    "source_code": SOURCE_CODE,
                    "dataset_version": source.dataset_version,
                    "license": source.license_identifier,
                    "attribution": result["provenance"][
                        "attribution"
                    ],
                    "boundary_id": str(boundary_id),
                    "geometry_sha256": geometry_checksum,
                    "manifest": manifest,
                }
            )

            asset = self.asset_store.save(
                document
            )

        except Exception as exc:

            logger.error(
                "Satellite validation or storage failed: %s",
                type(exc).__name__,
            )

            return self._fail(
                acquisition,
                "satellite_asset_failure",
                "Satellite result validation or storage failed.",
            )

        analysis = result["analysis"]

        publishable = analysis["publishable"]

        summary = (
            analysis["summary"]
            if publishable
            else None
        )

        fraction = (
            analysis["valid_pixel_fraction"]
            if analysis["selected_pixel_count"] > 0
            else None
        )

        flags = list(
            analysis["quality_flags"]
        )

        if analysis.get("search_truncated"):

            flags.append(
                "scene_search_truncated"
            )

        if (
            fraction is not None
            and fraction < 1
        ):

            flags.append(
                "partial_field_pixel_coverage"
            )

        if not publishable:

            flags.append(
                "ndvi_summary_withheld"
            )

        acquisition.asset_reference = asset.reference

        acquisition.payload_sha256 = asset.sha256

        observation = EnvironmentalObservation(
            field_boundary_id=boundary_id,
            source_id=source.id,
            source_variable_id=variable.id,
            acquisition_id=acquisition.id,
            variable_code_snapshot="ndvi",
            data_kind="numeric",
            numeric_value=(
                summary["mean"]
                if publishable
                else None
            ),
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
                    "No selected field pixel centres."
                    if analysis["selected_pixel_count"] == 0
                    else "Insufficient usable satellite pixels."
                )
            ),
            evidence_type="derived_indicator",
            temporal_kind="observation",
            valid_from=timestamp,
            valid_to=timestamp,
            issued_at=None,
            spatial_resolution_m=10.0,
            native_spatial_resolution=(
                "10 m reflectance; 20 m SCL"
            ),
            source_crs=str(result["crs"]),
            spatial_support="field_aggregate",
            aggregation_method=(
                "strict_center_arithmetic_mean"
            ),
            quality_status=(
                "warning"
                if publishable
                else "poor"
            ),
            quality_flags=sorted(set(flags)),
            valid_pixel_fraction=fraction,
            uncertainty_note=(
                "Satellite-derived vegetation indicator. "
                "Not a direct field measurement, disease "
                "diagnosis or yield prediction."
            ),
            processing_version=PROCESSING_VERSION,
            processing_metadata={
                "summary": summary,
                "analysis_status": analysis["status"],
                "publishable": publishable,
                "scene_id": analysis["scene_id"],
                "collection": COLLECTION,
                "acquisition_time": timestamp.isoformat(),
                "scene_cloud_cover": analysis.get(
                    "scene_cloud_cover"
                ),
                "selected_pixel_count": analysis[
                    "selected_pixel_count"
                ],
                "valid_pixel_count": analysis[
                    "valid_pixel_count"
                ],
                "excluded_pixel_count": analysis[
                    "excluded_pixel_count"
                ],
                "minimum_valid_fraction": analysis[
                    "minimum_valid_fraction"
                ],
                "minimum_valid_pixels": analysis[
                    "minimum_valid_pixels"
                ],
                "classification_resolution_m": 20,
                "scl_resampling": "nearest",
                "pixel_selection": "strict_interior_center",
                "search_truncated": analysis.get(
                    "search_truncated"
                ),
                "adapter_version": ADAPTER_VERSION,
                "geometry_sha256": geometry_checksum,
                "asset_reference": asset.reference,
                "asset_sha256": asset.sha256,
                "ndvi_asset": manifest["ndvi"],
                "derived_grid": manifest["derived_grid"],
            },
        )

        self.session.add_all(
            [observation]
        )

        acquisition.status = (
            "succeeded"
            if publishable
            else "no_data"
        )

        acquisition.finished_at = self._now()

        self.session.flush()

        return acquisition
