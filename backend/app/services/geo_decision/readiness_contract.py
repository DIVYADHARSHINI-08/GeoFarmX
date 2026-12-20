"""Versioned decision readiness assessment contracts."""

from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    model_validator,
)

from app.services.farm_profile.profile_contract import (
    ProfileIdentity,
)


READINESS_VERSION = "decision_readiness_v1"


ServiceCode = Literal[
    "crop_suitability",
    "water",
    "crop_health",
    "climate",
    "risk",
]


ReadinessStatus = Literal[
    "ready",
    "limited",
    "insufficient_data",
]


CheckStatus = Literal[
    "available",
    "missing",
    "not_evaluated",
]


class ReadinessModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )


class ReadinessCheck(ReadinessModel):

    code: str

    status: CheckStatus

    explanation: str

    observation_ids: list[UUID]

    context_reference_ids: list[UUID]

    @model_validator(mode="after")
    def validate_check(self):

        if self.status == "available":

            if not (
                self.observation_ids
                or self.context_reference_ids
            ):

                raise ValueError(
                    "Available checks require identified evidence."
                )

        if not self.explanation.strip():

            raise ValueError(
                "Readiness checks require explanations."
            )

        if len(self.observation_ids) != len(
            set(self.observation_ids)
        ):

            raise ValueError(
                "Duplicate readiness observation evidence."
            )

        if len(self.context_reference_ids) != len(
            set(self.context_reference_ids)
        ):

            raise ValueError(
                "Duplicate readiness context references."
            )

        return self


class ServiceReadiness(ReadinessModel):

    service_code: ServiceCode

    analysis_scope: str

    status: ReadinessStatus

    checks: list[ReadinessCheck]

    limitations: list[str]

    @model_validator(mode="after")
    def validate_service(self):

        if not self.checks:

            raise ValueError(
                "Readiness assessment requires checks."
            )

        codes = [
            check.code
            for check in self.checks
        ]

        if len(codes) != len(set(codes)):

            raise ValueError(
                "Duplicate readiness check."
            )

        if self.checks[0].status != "available":

            expected = "insufficient_data"

        elif all(
            check.status == "available"
            for check in self.checks
        ):

            expected = "ready"

        else:

            expected = "limited"

        if self.status != expected:

            raise ValueError(
                "Readiness status conflicts with evidence checks."
            )

        return self


class DecisionReadinessReport(ReadinessModel):

    policy_version: Literal[
        "decision_readiness_v1"
    ] = READINESS_VERSION

    identity: ProfileIdentity

    as_of: AwareDatetime

    assessments: list[ServiceReadiness]

    decision_readiness_assessed: Literal[True] = True

    crop_recommendations_generated: Literal[False] = False

    prediction_performed: Literal[False] = False

    external_acquisition_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_report(self):

        codes = [
            item.service_code
            for item in self.assessments
        ]

        expected = {
            "crop_suitability",
            "water",
            "crop_health",
            "climate",
            "risk",
        }

        if len(codes) != 5 or set(codes) != expected:

            raise ValueError(
                "Exactly five analytical services are required."
            )

        return self
