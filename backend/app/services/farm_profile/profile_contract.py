"""Versioned Unified Farm Profile evidence contract."""

import json

from collections import Counter
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)


SCHEMA_VERSION = "unified_farm_profile_v1"

GENERATION_VERSION = "farm_profile_engine_v1"


SectionName = Literal[
    "location",
    "agricultural",
    "soil",
    "terrain",
    "weather",
    "climate",
    "vegetation",
    "hydrology",
]


SectionStatus = Literal[
    "available",
    "partial",
    "no_data",
    "stale",
    "not_configured",
    "not_evaluated",
]


EvidenceType = Literal[
    "field_measurement",
    "satellite_estimate",
    "gridded_model",
    "reanalysis",
    "administrative_record",
    "user_reported",
    "derived_indicator",
    "model_prediction",
    "reference_knowledge",
]


EvidenceDisposition = Literal[
    "usable",
    "reference_only",
    "missing",
    "excluded",
]


EXPECTED_SECTIONS = (
    "location",
    "agricultural",
    "soil",
    "terrain",
    "weather",
    "climate",
    "vegetation",
    "hydrology",
)


class ContractModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )


class ProfileIdentity(ContractModel):

    farm_id: UUID

    field_id: UUID

    field_boundary_id: UUID

    boundary_version: int = Field(ge=1)

    geometry_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    area_m2: float = Field(gt=0)

    srid: Literal[4326] = 4326


class ProfileObservationEvidence(ContractModel):

    observation_id: UUID

    field_boundary_id: UUID

    acquisition_id: UUID

    source_code: str = Field(
        min_length=1,
        max_length=100,
    )

    variable_code: str = Field(
        min_length=1,
        max_length=100,
    )

    evidence_type: EvidenceType

    temporal_kind: Literal[
        "observation",
        "forecast",
        "static",
    ]

    spatial_support: Literal[
        "field_aggregate",
        "grid_cell",
        "point_sample",
        "regional",
        "unknown",
    ]

    value_status: Literal[
        "present",
        "missing",
        "invalid",
        "not_applicable",
    ]

    quality_status: Literal[
        "unknown",
        "good",
        "warning",
        "poor",
    ]

    disposition: EvidenceDisposition

    available_at: AwareDatetime

    valid_from: AwareDatetime | None = None

    valid_to: AwareDatetime | None = None

    issued_at: AwareDatetime | None = None

    unit: str | None = None

    reason: str | None = None

    @model_validator(mode="after")
    def validate_evidence(self):

        if self.temporal_kind == "static":

            if (
                self.valid_from is not None
                or self.valid_to is not None
            ):

                raise ValueError(
                    "Static evidence must not have "
                    "a temporal validity interval."
                )

        else:

            if (
                self.valid_from is None
                or self.valid_to is None
            ):

                raise ValueError(
                    "Temporal evidence requires "
                    "complete validity timestamps."
                )

            if self.valid_to < self.valid_from:

                raise ValueError(
                    "Invalid observation validity interval."
                )

        if self.disposition == "usable":

            if self.value_status != "present":

                raise ValueError(
                    "Usable evidence must contain a "
                    "present observation."
                )

            if self.quality_status not in (
                "good",
                "warning",
            ):

                raise ValueError(
                    "Unknown or poor-quality evidence "
                    "cannot be classified as usable."
                )

            if (
                self.temporal_kind == "forecast"
                and self.issued_at is None
            ):

                raise ValueError(
                    "Forecasts with unknown issue time "
                    "are reference-only."
                )

        if self.disposition == "missing":

            if self.value_status == "present":

                raise ValueError(
                    "Present observations cannot "
                    "be marked as missing."
                )

        if self.disposition == "reference_only":

            if self.value_status != "present":

                raise ValueError(
                    "Reference-only evidence must "
                    "contain a present observation."
                )

        if self.disposition != "usable":

            if not self.reason or not self.reason.strip():

                raise ValueError(
                    "Non-usable evidence requires "
                    "an explicit reason."
                )

        return self


class ProfileContextReference(ContractModel):

    reference_type: Literal[
        "boundary_record",
        "administrative_dataset",
        "hydrological_dataset",
        "cultivation_record",
        "growing_season",
        "reference_dataset",
    ]

    reference_id: UUID

    source_code: str | None = None

    dataset_version: str | None = None

    checksum_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )

    attribution: str | None = None

    license_identifier: str | None = None


class ProfileSection(ContractModel):

    name: SectionName

    status: SectionStatus

    data: dict[str, JsonValue] = Field(
        default_factory=dict
    )

    observations: list[
        ProfileObservationEvidence
    ] = Field(
        default_factory=list
    )

    context_references: list[
        ProfileContextReference
    ] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_section(self):

        observation_ids = [
            item.observation_id
            for item in self.observations
        ]

        if len(observation_ids) != len(
            set(observation_ids)
        ):

            raise ValueError(
                "Duplicate evidence within section."
            )

        usable = [
            item
            for item in self.observations
            if item.disposition == "usable"
        ]

        if self.status == "available":

            if not usable and not self.context_references:

                raise ValueError(
                    "Available section requires "
                    "identified supporting evidence."
                )

        if self.status in (
            "no_data",
            "stale",
            "not_configured",
            "not_evaluated",
        ):

            if usable:

                raise ValueError(
                    "Unavailable section cannot "
                    "contain usable evidence."
                )

        if self.status != "available":

            if not any(
                item.strip()
                for item in self.limitations
            ):

                raise ValueError(
                    "Incomplete or unavailable sections "
                    "require an explicit limitation."
                )

        json.dumps(
            self.data,
            allow_nan=False,
        )

        return self

    def evidence_counts(self):

        dispositions = Counter(
            item.disposition
            for item in self.observations
        )

        return {
            "linked": len(self.observations),
            "usable": dispositions["usable"],
            "reference_only": dispositions["reference_only"],
            "missing": dispositions["missing"],
            "excluded": dispositions["excluded"],
        }

    def to_snapshot(self):

        return {
            "status": self.status,

            "data": self.data,

            "source_codes": sorted({
                item.source_code
                for item in self.observations
            } | {
                item.source_code
                for item in self.context_references
                if item.source_code is not None
            }),

            "evidence_counts": self.evidence_counts(),

            "context_references": [
                item.model_dump(mode="json")
                for item in self.context_references
            ],

            "limitations": self.limitations,
        }


class UnifiedFarmProfileDraft(ContractModel):

    identity: ProfileIdentity

    as_of: AwareDatetime

    schema_version: Literal[
        "unified_farm_profile_v1"
    ] = SCHEMA_VERSION

    generation_version: Literal[
        "farm_profile_engine_v1"
    ] = GENERATION_VERSION

    sections: list[ProfileSection]

    @model_validator(mode="after")
    def validate_profile_integrity(self):

        names = [
            section.name
            for section in self.sections
        ]

        if (
            len(names) != len(EXPECTED_SECTIONS)
            or set(names) != set(EXPECTED_SECTIONS)
        ):

            raise ValueError(
                "Every profile section must appear "
                "exactly once."
            )

        seen_observations = set()

        for section in self.sections:

            for evidence in section.observations:

                if (
                    evidence.field_boundary_id
                    != self.identity.field_boundary_id
                ):

                    raise ValueError(
                        "Cross-boundary evidence is prohibited."
                    )

                if (
                    evidence.observation_id
                    in seen_observations
                ):

                    raise ValueError(
                        "Duplicate observation across "
                        "profile sections."
                    )

                seen_observations.add(
                    evidence.observation_id
                )

                if evidence.available_at > self.as_of:

                    raise ValueError(
                        "Evidence was unavailable "
                        "at the profile cutoff time."
                    )

                if evidence.issued_at is not None:

                    if evidence.issued_at > self.as_of:

                        raise ValueError(
                            "Future-issued evidence "
                            "cannot enter the profile."
                        )

                if evidence.temporal_kind == "observation":

                    if (
                        evidence.valid_to is not None
                        and evidence.valid_to > self.as_of
                    ):

                        raise ValueError(
                            "Future observation interval "
                            "cannot enter the profile."
                        )

                if (
                    evidence.temporal_kind == "forecast"
                    and evidence.disposition == "usable"
                ):

                    if evidence.valid_to <= self.as_of:

                        raise ValueError(
                            "Expired forecast cannot be "
                            "classified as usable."
                        )

        return self

    def observation_evidence(self):

        return [
            evidence
            for section in self.sections
            for evidence in section.observations
        ]

    def section_map(self):

        return {
            section.name: section
            for section in self.sections
        }

    def quality_summary(self):

        observations = self.observation_evidence()

        dispositions = Counter(
            item.disposition
            for item in observations
        )

        quality = Counter(
            item.quality_status
            for item in observations
        )

        section_status = {
            section.name: section.status
            for section in self.sections
        }

        available_sections = sum(
            status == "available"
            for status in section_status.values()
        )

        return {
            "section_count": len(EXPECTED_SECTIONS),

            "available_section_count": available_sections,

            "section_status": section_status,

            "linked_observation_count": len(observations),

            "usable_observation_count": dispositions["usable"],

            "reference_only_observation_count": (
                dispositions["reference_only"]
            ),

            "missing_observation_count": dispositions["missing"],

            "excluded_observation_count": dispositions["excluded"],

            "quality_status_counts": {
                status: quality[status]
                for status in (
                    "good",
                    "warning",
                    "poor",
                    "unknown",
                )
            },

            "decision_readiness_assessed": False,

            "interpretation": (
                "These counts describe evidence availability "
                "and screening, not predictive accuracy or "
                "agricultural recommendation readiness."
            ),
        }

    def storage_payload(self):

        sections = self.section_map()

        return {
            "field_boundary_id": self.identity.field_boundary_id,

            "schema_version": self.schema_version,

            "generation_version": self.generation_version,

            "as_of": self.as_of,

            "location_context": {
                "identity": self.identity.model_dump(
                    mode="json"
                ),
                **sections["location"].to_snapshot(),
            },

            "agricultural_context": (
                sections["agricultural"].to_snapshot()
            ),

            "environmental_summary": {
                name: sections[name].to_snapshot()
                for name in EXPECTED_SECTIONS
                if name not in (
                    "location",
                    "agricultural",
                )
            },

            "quality_summary": self.quality_summary(),
        }
