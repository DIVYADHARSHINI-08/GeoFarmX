from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.data_acquisition import DataAcquisition

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.acquisition.open_meteo import (
    OPEN_METEO_URL,
    EXPECTED_UNITS,
    OpenMeteoAdapter,
    WeatherAcquisitionError,
    WeatherForecastRequest,
)


UNIT_ALIASES = {
    "\u00b0C": "degC",
    "degC": "degC",
    "%": "%",
    "mm": "mm",
    "km/h": "km/h",
}


class WeatherPersistenceService:
    # The caller must authorize field access.
    # The caller manages commit and rollback.

    def __init__(
        self,
        session: Session,
        adapter: OpenMeteoAdapter,
        asset_store: AcquisitionAssetStore,
    ):

        self.session = session
        self.adapter = adapter
        self.asset_store = asset_store

        self.repository = SourceRegistryRepository(
            session
        )

    def _database_time(self):

        return self.session.scalar(
            select(func.clock_timestamp())
        )

    def _get_boundary_point(self, boundary_id):

        row = self.session.execute(
            text(
                "SELECT "
                "ST_Y(ST_PointOnSurface(geometry)) AS latitude, "
                "ST_X(ST_PointOnSurface(geometry)) AS longitude "
                "FROM field_boundaries "
                "WHERE id = :boundary_id "
                "AND ST_SRID(geometry) = 4326 "
                "AND NOT ST_IsEmpty(geometry) "
                "AND ST_IsValid(geometry)"
            ),
            {"boundary_id": boundary_id},
        ).mappings().one_or_none()

        if row is None:

            raise WeatherAcquisitionError(
                "Valid field boundary was not found."
            )

        return row

    def acquire(
        self,
        *,
        boundary_id: UUID,
        forecast_days: int = 1,
        variables: list[str] | None = None,
    ) -> DataAcquisition:

        source = self.repository.get_by_code(
            "open_meteo_forecast",
            for_update=True,
        )

        if source is None:

            raise WeatherAcquisitionError(
                "Weather source is not registered."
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
            or source.endpoint_url != OPEN_METEO_URL
            or source.access_method != "api"
            or source.coverage_scope != "global"
        ):

            raise WeatherAcquisitionError(
                "Weather source is not eligible for acquisition."
            )

        if not self.adapter.noncommercial_access_confirmed:

            raise WeatherAcquisitionError(
                "Non-commercial access is not confirmed."
            )

        point = self._get_boundary_point(boundary_id)

        request = WeatherForecastRequest(
            latitude=point["latitude"],
            longitude=point["longitude"],
            forecast_days=forecast_days,
            variables=(
                variables
                if variables is not None
                else list(EXPECTED_UNITS)
            ),
        )

        source_variables = {
            variable.code: variable
            for variable in
            self.repository.list_variables(source.id)
        }

        for code in request.variables:

            variable = source_variables.get(code)

            if (
                variable is None
                or not variable.is_enabled
                or variable.data_kind != "numeric"
                or variable.evidence_type != "model_prediction"
            ):

                raise WeatherAcquisitionError(
                    f"Source variable is not eligible: {code}."
                )

            expected = UNIT_ALIASES[EXPECTED_UNITS[code]]

            if UNIT_ALIASES.get(variable.native_unit) != expected:

                raise WeatherAcquisitionError(
                    f"Registered unit mismatch: {code}."
                )

            if (
                variable.canonical_unit is not None
                and UNIT_ALIASES.get(
                    variable.canonical_unit
                ) != expected
            ):

                raise WeatherAcquisitionError(
                    f"Unsupported unit conversion: {code}."
                )

        acquisition = DataAcquisition(
            source_id=source.id,
            field_boundary_id=boundary_id,
            status="queued",
            request_parameters=request.model_dump(mode="json"),
            source_code_snapshot=source.code,
            provider_snapshot=source.provider,
            dataset_version_snapshot=source.dataset_version,
            license_identifier_snapshot=source.license_identifier,
            attribution_snapshot=source.attribution,
        )

        self.session.add(acquisition)
        self.session.flush()

        acquisition.status = "running"
        acquisition.started_at = self._database_time()

        self.session.flush()

        try:

            batch = self.adapter.fetch(request)

        except WeatherAcquisitionError:

            acquisition.status = "failed"
            acquisition.error_code = "weather_provider_failure"
            acquisition.error_message = "Weather acquisition failed."
            acquisition.finished_at = self._database_time()

            self.session.flush()

            return acquisition

        asset = self.asset_store.save(batch)

        acquisition.asset_reference = asset.reference
        acquisition.payload_sha256 = asset.sha256

        observations = []

        for item in batch.observations:

            variable = source_variables[item.variable_code]

            flags = [
                "forecast_issue_time_unavailable",
                "point_based_model_estimate",
            ]

            if item.missing:

                flags.append("provider_value_missing")

            observation = EnvironmentalObservation(
                field_boundary_id=boundary_id,
                source_id=source.id,
                source_variable_id=variable.id,
                acquisition_id=acquisition.id,
                variable_code_snapshot=variable.code,
                data_kind="numeric",
                numeric_value=item.value,
                text_value=None,
                native_unit=item.native_unit,
                unit=UNIT_ALIASES[item.native_unit],
                value_status=(
                    "missing" if item.missing else "present"
                ),
                missing_reason=(
                    "provider_value_missing"
                    if item.missing
                    else None
                ),
                evidence_type="model_prediction",
                temporal_kind="forecast",
                valid_from=item.period_start or item.valid_at,
                valid_to=item.valid_at,
                issued_at=None,
                spatial_resolution_m=None,
                native_spatial_resolution=(
                    source.native_spatial_resolution
                ),
                source_crs=None,
                spatial_support="point_sample",
                aggregation_method=(
                    "preceding_hour_sum"
                    if item.variable_code == "precipitation"
                    else "instantaneous"
                ),
                quality_status="unknown",
                quality_flags=flags,
                uncertainty_note=(
                    "Model-derived point data, not a direct "
                    "field measurement. Issue time unavailable."
                ),
                processing_version="open-meteo-normalization-v1",
                processing_metadata={
                    "forecast_issue_time_status": "not_provided",
                    "acquired_at": batch.acquired_at.isoformat(),
                    "requested_latitude": batch.requested_latitude,
                    "requested_longitude": batch.requested_longitude,
                    "provider_latitude": batch.provider_latitude,
                    "provider_longitude": batch.provider_longitude,
                    "coordinate_crs": "EPSG:4326",
                    "asset_sha256": asset.sha256,
                    "asset_reference": asset.reference,
                    "asset_format": "normalized_json",
                    "attribution": batch.attribution,
                },
            )

            observations.append(observation)

        self.session.add_all(observations)

        acquisition.status = (
            "succeeded"
            if any(not item.missing for item in batch.observations)
            else "no_data"
        )

        acquisition.finished_at = self._database_time()

        self.session.flush()

        return acquisition
