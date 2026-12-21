"""Governed persistence of partial crop analytical reports."""

import hashlib
import json

from datetime import datetime, timezone

from uuid import UUID

from sqlalchemy import select, text

from app.models.analysis_run import AnalysisRun
from app.models.decision_result import DecisionResult
from app.models.decision_evidence import DecisionEvidence

from app.models.farm import Farm
from app.models.field import Field
from app.models.field_boundary import FieldBoundary

from app.models.unified_farm_profile import (
    UnifiedFarmProfile,
)

from app.models.profile_observation import (
    ProfileObservation,
)

from app.services.geo_decision.crop_analysis import (
    ANALYSIS_VERSION,
    analyze_saved_crop,
)


SERVICE_CODE = "crop_reference_analysis"


class CropAnalysisPersistenceError(ValueError):

    pass


def require(condition, message):

    if not condition:

        raise CropAnalysisPersistenceError(message)


def calculate_report_sha256(report):

    payload = json.dumps(
        report,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=True,
    ).encode("utf-8")

    return hashlib.sha256(payload).hexdigest()


def collect_evidence_roles(report):

    roles = {}

    def add(identifier, role, explanation):

        require(
            isinstance(identifier, str),
            "Invalid analytical evidence identity.",
        )

        try:

            identifier = UUID(identifier)

        except ValueError as exc:

            raise CropAnalysisPersistenceError(
                "Invalid analytical evidence identity."
            ) from exc

        require(
            identifier not in roles,
            "Duplicate analytical evidence relationship.",
        )

        roles[identifier] = (
            role,
            explanation,
        )

    for scenario in report["regional_context"]["scenarios"]:

        add(
            scenario["observation_id"],
            "contextual",
            "Historical regional GAEZ crop suitability "
            "context; not an overall crop recommendation.",
        )

    rainfall = report["constraints"]["annual_rainfall"]

    provenance = rainfall["evidence_provenance"]

    identifiers = provenance["observation_ids"]

    require(
        len(identifiers)
        == provenance["observation_count"]
        == rainfall["annual_evidence"]["valid_days"],
        "Annual rainfall evidence count mismatch.",
    )

    for identifier in identifiers:

        if rainfall["status"] == "insufficient_data":

            role = "limiting"

            explanation = (
                "Available daily rainfall evidence from "
                "an incomplete annual observation period."
            )

        else:

            role = "supporting"

            explanation = (
                "Daily historical rainfall observation "
                "used in annual rainfall reference screening."
            )

        add(
            identifier,
            role,
            explanation,
        )

    return roles


class CropAnalysisPersistenceService:

    def __init__(self, session):

        self.session = session

    def create(
        self,
        *,
        owner_id,
        farm_id,
        field_id,
        boundary_version,
        profile_id,
        crop_code,
        year,
    ):

        require(
            self.session.in_transaction(),
            "An active database transaction is required.",
        )

        require(
            not self.session.new
            and not self.session.dirty
            and not self.session.deleted,
            "Pending unrelated database changes detected.",
        )

        isolation = self.session.execute(
            text("SHOW transaction_isolation")
        ).scalar_one()

        require(
            isolation == "repeatable read",
            "Repeatable-read transaction is required.",
        )

        read_only = self.session.execute(
            text("SHOW transaction_read_only")
        ).scalar_one()

        require(
            read_only == "off",
            "A writable transaction is required.",
        )

        require(
            all(
                isinstance(value, UUID)
                for value in (
                    owner_id,
                    farm_id,
                    field_id,
                    profile_id,
                )
            ),
            "Invalid analysis identity.",
        )

        require(
            type(boundary_version) is int
            and boundary_version >= 1,
            "Invalid boundary version.",
        )

        profile = self.session.scalar(
            select(UnifiedFarmProfile)
            .join(
                FieldBoundary,
                UnifiedFarmProfile.field_boundary_id
                == FieldBoundary.id,
            )
            .join(
                Field,
                FieldBoundary.field_id == Field.id,
            )
            .join(
                Farm,
                Field.farm_id == Farm.id,
            )
            .where(
                UnifiedFarmProfile.id == profile_id,
                UnifiedFarmProfile.status.in_(
                    ("partial", "ready")
                ),
                FieldBoundary.version == boundary_version,
                Field.id == field_id,
                Field.is_active.is_(True),
                Farm.id == farm_id,
                Farm.owner_id == owner_id,
                Farm.is_active.is_(True),
            )
        )

        require(
            profile is not None,
            "Owned saved farm profile unavailable.",
        )

        with self.session.begin_nested():

            run = AnalysisRun(
                profile_id=profile.id,

                service_code=SERVICE_CODE,

                method_name=(
                    "Governed crop reference analysis"
                ),

                method_type="rule_based",

                method_version=ANALYSIS_VERSION,

                status="queued",

                input_parameters={
                    "crop_code": crop_code,
                    "assessment_year": year,
                    "profile_id": str(profile.id),
                    "profile_version": profile.version,
                    "field_boundary_id": str(
                        profile.field_boundary_id
                    ),
                    "boundary_version": boundary_version,
                },

                feature_snapshot={},

                execution_metadata={},
            )

            self.session.add(run)

            self.session.flush()

            run.started_at = max(
                datetime.now(timezone.utc),
                run.created_at,
            )

            run.status = "running"

            self.session.flush()

            report = analyze_saved_crop(
                self.session,
                profile,
                crop_code,
                year,
            )

            require(
                report["profile_id"] == str(profile.id)

                and report["profile_version"]
                == profile.version

                and report["field_boundary_id"]
                == str(profile.field_boundary_id)

                and report["boundary_version"]
                == boundary_version

                and report["crop_code"] == crop_code

                and report["assessment_year"] == year,

                "Analytical report identity mismatch.",
            )

            require(
                report["overall_suitability"]
                == "not_assessed"

                and report["suitability_score"] is None

                and report["rank"] is None

                and report["prediction_performed"] is False

                and report["recommendation_generated"]
                is False

                and report["actual_crop_inferred"] is False

                and report["external_acquisition_performed"]
                is False,

                "Unsupported analytical claim.",
            )

            require(
                report["analysis_status"] in (
                    "partial",
                    "insufficient_data",
                ),
                "Unexpected crop analytical status.",
            )

            roles = collect_evidence_roles(report)

            if roles:

                linked = set(
                    self.session.scalars(
                        select(
                            ProfileObservation.observation_id
                        ).where(
                            ProfileObservation.profile_id
                            == profile.id,

                            ProfileObservation.field_boundary_id
                            == profile.field_boundary_id,

                            ProfileObservation.observation_id.in_(
                                list(roles)
                            ),
                        )
                    ).all()
                )

                require(
                    linked == set(roles),
                    "Evidence is not linked to the saved profile.",
                )

            report_hash = calculate_report_sha256(
                report
            )

            result = DecisionResult(
                analysis_run_id=run.id,

                profile_id=profile.id,

                crop_id=UUID(report["crop_id"]),

                result_code=(
                    f"crop_reference_{crop_code}"
                ),

                category="crop_suitability",

                title=(
                    report["common_name"]
                    + " scientific reference analysis"
                ),

                status="insufficient_data",

                score=None,
                score_label=None,
                rank=None,

                summary=(
                    "Crop reference analysis: "
                    + report["analysis_status"]
                ),

                explanation=(
                    "Regional suitability and rainfall "
                    "reference screening are reported "
                    "separately. Overall crop suitability "
                    "has not been assessed."
                ),

                confidence_level="unknown",
                confidence_basis=None,

                limitations="\n".join(
                    report["limitations"]
                ),

                valid_until=None,

                result_payload={
                    "result_type":
                        "crop_reference_analysis",

                    "report_sha256": report_hash,

                    "report": report,
                },

                explanation_details={
                    "evaluated_constraint_count":
                        report["evaluated_constraint_count"],

                    "linked_observation_count":
                        len(roles),

                    "overall_suitability":
                        "not_assessed",
                },
            )

            self.session.add(result)

            self.session.flush()

            self.session.add_all([
                DecisionEvidence(
                    decision_result_id=result.id,
                    profile_id=profile.id,
                    observation_id=identifier,
                    evidence_role=role,
                    explanation=explanation,
                )

                for identifier, (
                    role, explanation
                ) in sorted(
                    roles.items(),
                    key=lambda item: str(item[0]),
                )
            ])

            run.execution_metadata = {
                "result_type":
                    "crop_reference_analysis",

                "report_sha256": report_hash,

                "decision_result_id":
                    str(result.id),

                "evidence_count": len(roles),

                "analysis_status":
                    report["analysis_status"],

                "prediction_performed": False,

                "recommendation_generated": False,

                "external_acquisition_performed": False,
            }

            run.feature_snapshot = {
                "profile_id": str(profile.id),

                "profile_version": profile.version,

                "crop_code": crop_code,

                "assessment_year": year,

                "requirements_version":
                    report["requirements_version"],
            }

            run.limitations = "\n".join(
                report["limitations"]
            )

            run.finished_at = max(
                datetime.now(timezone.utc),
                run.started_at,
            )

            run.status = "succeeded"

            self.session.flush()

        return run
