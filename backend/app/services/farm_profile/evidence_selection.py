"""Governed evidence screening for Unified Farm Profiles."""

import math

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.data_acquisition import DataAcquisition
from app.models.data_source import DataSource
from app.models.source_variable import SourceVariable
from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.farm_profile.profile_contract import (
    ProfileObservationEvidence,
)


SELECTION_VERSION = "farm_profile_evidence_selection_v1"


SOURCE_SECTIONS = {
    "soilgrids_global": "soil",
    "copernicus_dem_glo30": "terrain",
    "open_meteo_forecast": "weather",
    "open_meteo_era5_land_daily": "climate",
    "open_meteo_era5_daily": "climate",
    "sentinel2_l2a": "vegetation",
    "fao_gaez_v5": "agricultural",
}


class EvidenceSelectionError(RuntimeError):

    """Environmental evidence failed structural validation."""


@dataclass(frozen=True)
class ScreenedEvidence:

    section: str

    reference: ProfileObservationEvidence

    observation: Any

    acquisition: Any

    source: Any

    variable: Any


def require(condition, message):

    if not condition:

        raise EvidenceSelectionError(message)


def is_aware(value):

    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def finite_numeric(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def classify_evidence(
    observation,
    acquisition,
    source,
    variable,
    as_of,
):

    require(
        is_aware(as_of),
        "Profile cutoff must be timezone-aware.",
    )

    require(
        observation.acquisition_id == acquisition.id,
        "Observation acquisition mismatch.",
    )

    require(
        observation.field_boundary_id
        == acquisition.field_boundary_id,
        "Cross-boundary acquisition mismatch.",
    )

    require(
        observation.source_id == source.id
        == acquisition.source_id
        == variable.source_id,
        "Observation source identity mismatch.",
    )

    require(
        observation.source_variable_id == variable.id,
        "Observation variable identity mismatch.",
    )

    require(
        source.code in SOURCE_SECTIONS,
        "Source has no approved profile section mapping.",
    )

    require(
        is_aware(observation.created_at)
        and is_aware(acquisition.finished_at),
        "Observation availability time is invalid.",
    )

    available_at = max(
        observation.created_at,
        acquisition.finished_at,
    )

    if available_at > as_of:

        return None

    if (
        observation.issued_at is not None
        and observation.issued_at > as_of
    ):

        return None

    if (
        observation.temporal_kind == "observation"
        and observation.valid_to is not None
        and observation.valid_to > as_of
    ):

        return None

    disposition = "usable"

    reason = None

    if (
        not source.is_enabled
        or source.access_status != "available"
        or source.license_status != "permitted"
        or not is_aware(source.license_checked_at)
        or source.license_checked_at > as_of
    ):

        disposition = "excluded"

        reason = (
            "Source is not currently eligible under "
            "registered access and licence governance."
        )

    elif (
        source.code != acquisition.source_code_snapshot
        or not acquisition.license_identifier_snapshot
        or acquisition.license_identifier_snapshot
        != source.license_identifier
        or not acquisition.attribution_snapshot
    ):

        disposition = "excluded"

        reason = (
            "Acquisition source provenance or licence "
            "snapshot is inconsistent."
        )

    elif not variable.is_enabled:

        disposition = "excluded"

        reason = "Source variable is disabled."

    elif acquisition.status not in (
        "succeeded",
        "no_data",
    ):

        disposition = "excluded"

        reason = (
            "Acquisition did not reach an approved "
            "terminal evidence status."
        )

    elif (
        observation.variable_code_snapshot != variable.code
        or observation.data_kind != variable.data_kind
        or observation.evidence_type != variable.evidence_type
    ):

        disposition = "excluded"

        reason = (
            "Observation identity differs from "
            "registered variable metadata."
        )

    elif observation.value_status == "missing":

        disposition = "missing"

        reason = "Provider observation is unavailable."

    elif observation.value_status != "present":

        disposition = "excluded"

        reason = (
            "Observation is invalid or not applicable."
        )

    elif acquisition.status == "no_data":

        disposition = "excluded"

        reason = (
            "Present value conflicts with no-data "
            "acquisition status."
        )

    elif (
        observation.data_kind == "numeric"
        and not finite_numeric(
            observation.numeric_value
        )
    ):

        disposition = "excluded"

        reason = "Observation numeric value is invalid."

    elif (
        observation.data_kind in (
            "categorical",
            "text",
        )
        and (
            not isinstance(
                observation.text_value,
                str,
            )
            or not observation.text_value.strip()
        )
    ):

        disposition = "excluded"

        reason = "Observation text value is invalid."

    elif (
        observation.unit
        != (
            variable.canonical_unit
            or variable.native_unit
        )
    ):

        disposition = "excluded"

        reason = (
            "Observation unit differs from the "
            "registered canonical unit."
        )

    elif (
        observation.temporal_kind == "forecast"
        and observation.valid_to is not None
        and observation.valid_to <= as_of
    ):

        disposition = "reference_only"

        reason = (
            "Historical forecast validity period "
            "has expired."
        )

    elif (
        observation.temporal_kind == "forecast"
        and observation.issued_at is None
    ):

        disposition = "reference_only"

        reason = "Forecast issue time is unavailable."

    elif (
        observation.quality_status
        not in ("good", "warning")
    ):

        disposition = "reference_only"

        reason = (
            "Observation quality is unknown or poor."
        )

    elif observation.spatial_support == "unknown":

        disposition = "reference_only"

        reason = "Spatial support is unavailable."

    reference = ProfileObservationEvidence(
        observation_id=observation.id,

        field_boundary_id=(
            observation.field_boundary_id
        ),

        acquisition_id=acquisition.id,

        source_code=source.code,

        variable_code=(
            observation.variable_code_snapshot
        ),

        evidence_type=observation.evidence_type,

        temporal_kind=observation.temporal_kind,

        spatial_support=observation.spatial_support,

        value_status=observation.value_status,

        quality_status=observation.quality_status,

        disposition=disposition,

        available_at=available_at,

        valid_from=observation.valid_from,

        valid_to=observation.valid_to,

        issued_at=observation.issued_at,

        unit=observation.unit,

        reason=reason,
    )

    return ScreenedEvidence(
        section=SOURCE_SECTIONS[source.code],
        reference=reference,
        observation=observation,
        acquisition=acquisition,
        source=source,
        variable=variable,
    )


class FarmProfileEvidenceRepository:

    """Read-only evidence screening repository."""

    def __init__(
        self,
        session: Session,
    ):

        self.session = session

    def collect(
        self,
        *,
        boundary_id: UUID,
        as_of: datetime,
    ):

        require(
            is_aware(as_of),
            "Profile cutoff must be timezone-aware.",
        )

        require(
            self.session.in_transaction(),
            "Evidence collection requires "
            "an explicit transaction.",
        )

        statement = (
            select(
                EnvironmentalObservation,
                DataAcquisition,
                DataSource,
                SourceVariable,
            )
            .join(
                DataAcquisition,
                EnvironmentalObservation.acquisition_id
                == DataAcquisition.id,
            )
            .join(
                DataSource,
                EnvironmentalObservation.source_id
                == DataSource.id,
            )
            .join(
                SourceVariable,
                EnvironmentalObservation.source_variable_id
                == SourceVariable.id,
            )
            .where(
                EnvironmentalObservation.field_boundary_id
                == boundary_id,

                DataAcquisition.field_boundary_id
                == boundary_id,

                DataSource.code.in_(
                    tuple(SOURCE_SECTIONS)
                ),

                EnvironmentalObservation.created_at
                <= as_of,

                DataAcquisition.finished_at.is_not(None),

                DataAcquisition.finished_at
                <= as_of,
            )
            .order_by(
                DataSource.code.asc(),
                DataAcquisition.finished_at.asc(),
                EnvironmentalObservation.variable_code_snapshot.asc(),
                EnvironmentalObservation.valid_from.asc().nulls_first(),
                EnvironmentalObservation.id.asc(),
            )
        )

        rows = self.session.execute(
            statement
        ).all()

        screened = []

        seen = set()

        for (
            observation,
            acquisition,
            source,
            variable,
        ) in rows:

            require(
                observation.field_boundary_id == boundary_id,
                "Unexpected observation boundary.",
            )

            require(
                observation.id not in seen,
                "Duplicate environmental observation.",
            )

            seen.add(observation.id)

            evidence = classify_evidence(
                observation,
                acquisition,
                source,
                variable,
                as_of,
            )

            if evidence is not None:

                screened.append(evidence)

        return screened
