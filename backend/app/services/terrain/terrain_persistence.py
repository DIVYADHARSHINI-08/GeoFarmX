"""
GeoFarmX terrain persistence.

The caller must authorize field access and manage
transaction commit or rollback.
"""

import hashlib
import json
import math
import tempfile

from pathlib import Path
from uuid import UUID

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

from app.services.terrain.copernicus_dem_adapter import (
    SOURCE_CODE,
    DEM_ENDPOINT,
    TerrainAcquisitionError,
)

from app.services.terrain.terrain_processing import (
    PROCESSING_VERSION,
)

from app.services.terrain.terrain_asset_store import (
    TerrainTileStore,
)


DEM_LICENSE_IDENTIFIER = "COP-DEM-GLO-30-F"

TERRAIN_VARIABLES = {
    "elevation": {
        "name": "Mean surface elevation",
        "unit": "m",
        "summary": "elevation",
        "value": "mean",
        "fraction": "valid_elevation_fraction",
    },
    "slope": {
        "name": "Mean slope",
        "unit": "deg",
        "summary": "slope_degrees",
        "value": "mean",
        "fraction": "valid_slope_fraction",
    },
    "aspect": {
        "name": "Circular mean downhill aspect",
        "unit": "deg",
        "summary": "aspect_degrees",
        "value": "mean_direction",
        "fraction": "valid_aspect_fraction",
    },
}


class TerrainAssetDocument(BaseModel):

    schema_version: str = "terrain-acquisition-v1"

    data: dict


def validate_analysis(analysis):

    if analysis.get(
        "processing_version"
    ) != PROCESSING_VERSION:

        raise TerrainAcquisitionError(
            "Unexpected terrain processing version."
        )

    selected = analysis["selected_pixel_count"]

    if not isinstance(selected, int) or selected < 0:

        raise TerrainAcquisitionError(
            "Invalid terrain pixel count."
        )

    for code, definition in TERRAIN_VARIABLES.items():

        summary = analysis[
            definition["summary"]
        ]

        count = summary["count"]

        value = summary[
            definition["value"]
        ]

        fraction = analysis[
            definition["fraction"]
        ]

        if (
            not isinstance(count, int)
            or not 0 <= count <= selected
        ):

            raise TerrainAcquisitionError(
                f"Invalid {code} pixel count."
            )

        expected = (
            count / selected
            if selected
            else None
        )

        if fraction != expected:

            raise TerrainAcquisitionError(
                f"Inconsistent {code} pixel coverage."
            )

        if count == 0 and value is not None:

            raise TerrainAcquisitionError(
                "Value exists without valid terrain pixels."
            )

        if code != "aspect" and count > 0 and value is None:

            raise TerrainAcquisitionError(
                "Missing terrain mean despite valid pixels."
            )

        if value is not None:

            if not math.isfinite(value):

                raise TerrainAcquisitionError(
                    "Nonfinite terrain observation."
                )

            if code == "slope" and not 0 <= value <= 90:

                raise TerrainAcquisitionError(
                    "Invalid slope angle."
                )

            if code == "aspect" and not 0 <= value < 360:

                raise TerrainAcquisitionError(
                    "Invalid aspect direction."
                )

    elevation = analysis["elevation"]

    if elevation["count"]:

        if not (
            elevation["minimum"]
            <= elevation["mean"]
            <= elevation["maximum"]
        ):

            raise TerrainAcquisitionError(
                "Inconsistent elevation statistics."
            )


class TerrainPersistenceService:

    def __init__(
        self,
        session,
        adapter,
        asset_store: AcquisitionAssetStore,
        tile_store: TerrainTileStore,
    ):

        self.session = session

        self.adapter = adapter

        self.asset_store = asset_store

        self.tile_store = tile_store

        self.repository = SourceRegistryRepository(
            session
        )

    def _now(self):

        return self.session.scalar(
            select(func.clock_timestamp())
        )

    def _get_geometry(
        self,
        boundary_id,
    ):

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
            {"boundary_id": boundary_id},
        )

        if geometry is None:

            raise TerrainAcquisitionError(
                "Valid field boundary not found."
            )

        return json.loads(geometry)

    def acquire(
        self,
        *,
        boundary_id: UUID,
        coordinate_sharing_confirmed: bool = False,
    ):

        if coordinate_sharing_confirmed is not True:

            raise TerrainAcquisitionError(
                "Field location sharing confirmation required."
            )

        source = self.repository.get_by_code(
            SOURCE_CODE,
            for_update=True,
        )

        if (
            source is None
            or not source.is_enabled
            or source.access_status != "available"
            or source.license_status != "permitted"
            or source.license_checked_at is None
            or source.license_identifier != DEM_LICENSE_IDENTIFIER
            or not source.attribution
            or source.endpoint_url != DEM_ENDPOINT
            or source.category != "terrain"
            or source.access_method != "download"
            or source.coverage_scope != "global"
        ):

            raise TerrainAcquisitionError(
                "Copernicus DEM source is not eligible."
            )

        variables = {
            variable.code: variable
            for variable in
            self.repository.list_variables(source.id)
        }

        for code, definition in TERRAIN_VARIABLES.items():

            variable = variables.get(code)

            if (
                variable is None
                or not variable.is_enabled
                or variable.data_kind != "numeric"
                or variable.evidence_type != "derived_indicator"
                or variable.native_unit != definition["unit"]
                or variable.canonical_unit != definition["unit"]
            ):

                raise TerrainAcquisitionError(
                    f"Ineligible terrain variable: {code}."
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
            request_parameters={
                "boundary_id": str(boundary_id),
                "geometry_sha256": geometry_checksum,
                "coordinate_sharing_confirmed": True,
                "variables": list(TERRAIN_VARIABLES),
            },
            source_code_snapshot=source.code,
            provider_snapshot=source.provider,
            dataset_version_snapshot=source.dataset_version,
            license_identifier_snapshot=source.license_identifier,
            attribution_snapshot=source.attribution,
        )

        self.session.add(
            acquisition
        )

        self.session.flush()

        acquisition.status = "running"

        acquisition.started_at = self._now()

        self.session.flush()

        try:

            with tempfile.TemporaryDirectory() as directory:

                result = self.adapter.fetch_field(
                    geometry,
                    Path(directory),
                    coordinate_sharing_confirmed=True,
                )

                if result["source_code"] != SOURCE_CODE:

                    raise TerrainAcquisitionError(
                        "Unexpected terrain source."
                    )

                analysis = result["analysis"]

                validate_analysis(
                    analysis
                )

                tiles = [
                    self.tile_store.manifest_entry(
                        tile
                    )
                    for tile in result["tiles"]
                ]

                if not tiles:

                    raise TerrainAcquisitionError(
                        "Terrain result contains no source tiles."
                    )

                document = TerrainAssetDocument(
                    data={
                        "source_code": SOURCE_CODE,
                        "dataset_version": source.dataset_version,
                        "license": source.license_identifier,
                        "attribution": source.attribution,
                        "boundary_id": str(boundary_id),
                        "geometry_sha256": geometry_checksum,
                        "dataset_type": result["dataset_type"],
                        "horizontal_crs": result["horizontal_crs"],
                        "vertical_reference": result["vertical_reference"],
                        "nominal_resolution_m": result["nominal_resolution_m"],
                        "native_resolution_degrees": result["native_resolution_degrees"],
                        "analysis": analysis,
                        "tiles": tiles,
                    }
                )

                asset = self.asset_store.save(
                    document
                )

        except TerrainAcquisitionError:

            acquisition.status = "failed"

            acquisition.error_code = (
                "terrain_acquisition_failure"
            )

            acquisition.error_message = (
                "DEM acquisition or validation failed."
            )

            acquisition.finished_at = self._now()

            self.session.flush()

            return acquisition

        acquisition.asset_reference = (
            asset.reference
        )

        acquisition.payload_sha256 = (
            asset.sha256
        )

        observations = []

        for code, definition in TERRAIN_VARIABLES.items():

            summary = analysis[
                definition["summary"]
            ]

            value = summary[
                definition["value"]
            ]

            fraction = analysis[
                definition["fraction"]
            ]

            flags = list(
                analysis["quality_flags"]
            )

            if (
                fraction is not None
                and fraction < 1
            ):

                flags.append(
                    "partial_metric_coverage"
                )

            if value is None:

                flags.append(
                    "terrain_metric_unavailable"
                )

            observation = EnvironmentalObservation(
                field_boundary_id=boundary_id,
                source_id=source.id,
                source_variable_id=variables[code].id,
                acquisition_id=acquisition.id,
                variable_code_snapshot=code,
                data_kind="numeric",
                numeric_value=value,
                text_value=None,
                native_unit=definition["unit"],
                unit=definition["unit"],
                value_status=(
                    "present"
                    if value is not None
                    else "missing"
                ),
                missing_reason=(
                    "No usable terrain metric."
                    if value is None
                    else None
                ),
                evidence_type="derived_indicator",
                temporal_kind="static",
                valid_from=None,
                valid_to=None,
                issued_at=None,
                spatial_resolution_m=30.0,
                native_spatial_resolution="1 arc-second",
                source_crs="EPSG:4326",
                spatial_support="field_aggregate",
                aggregation_method=(
                    "strict_center_circular_mean"
                    if code == "aspect"
                    else "strict_center_arithmetic_mean"
                ),
                quality_status=(
                    "warning"
                    if value is not None
                    else "poor"
                ),
                quality_flags=sorted(
                    set(flags)
                ),
                valid_pixel_fraction=fraction,
                uncertainty_note=(
                    "DSM-derived terrain indicator. "
                    "Not a certified survey. "
                    "Contains surface and vegetation effects."
                ),
                processing_version=PROCESSING_VERSION,
                processing_metadata={
                    "summary": summary,
                    "selected_pixel_count": (
                        analysis["selected_pixel_count"]
                    ),
                    "valid_pixel_fraction": fraction,
                    "vertical_reference": "EGM2008",
                    "pixel_selection": "strict_interior_center",
                    "geometry_sha256": geometry_checksum,
                    "tiles": tiles,
                    "asset_reference": asset.reference,
                    "asset_sha256": asset.sha256,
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
            if analysis["elevation"]["count"] > 0
            else "no_data"
        )

        acquisition.finished_at = self._now()

        self.session.flush()

        return acquisition
