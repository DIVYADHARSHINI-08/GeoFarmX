"""Governed persistence of GeoDecision readiness assessments."""

import hashlib
import json

from uuid import UUID

from sqlalchemy import select, text

from app.models import (
    UnifiedFarmProfile,
    AnalysisRun,
    DecisionResult,
    DecisionEvidence,
)

from app.repositories.field_repository import (
    FieldRepository,
)

from app.repositories.boundary_repository import (
    BoundaryRepository,
)

from app.services.geo_decision.profile_adapter import (
    restore_saved_profile,
)

from app.services.geo_decision.readiness_engine import (
    assess_profile_readiness,
)


SERVICE_CODE = "decision_readiness"

METHOD_NAME = "GeoFarmX evidence readiness assessment"

PERSISTENCE_VERSION = "decision_readiness_persistence_v1"


class DecisionReadinessPersistenceError(RuntimeError):

    """Decision readiness persistence failed."""


def require(condition, message):

    if not condition:
        raise DecisionReadinessPersistenceError(message)


def canonical_sha256(payload):

    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


class DecisionReadinessPersistenceService:

    """
    Persist readiness findings without producing predictions.

    The caller controls the outer database transaction.
    Failed writes are isolated by a nested transaction.
    """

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
    ):

        require(
            self.session.in_transaction(),
            "An active database transaction is required.",
        )

        require(
            all(
                isinstance(identifier, UUID)
                for identifier in (
                    owner_id,
                    farm_id,
                    field_id,
                    profile_id,
                )
            ),
            "Invalid decision input identity.",
        )

        require(
            isinstance(boundary_version, int)
            and not isinstance(boundary_version, bool)
            and boundary_version >= 1,
            "Invalid boundary version.",
        )

        isolation = self.session.scalar(
            text("SHOW transaction_isolation")
        )

        require(
            isolation == "repeatable read",
            "Decision persistence requires repeatable read.",
        )

        readonly = self.session.scalar(
            text("SHOW transaction_read_only")
        )

        require(
            readonly == "off",
            "Decision persistence requires a writable transaction.",
        )

        field = FieldRepository(
            self.session
        ).get_owned(
            owner_id=owner_id,
            farm_id=farm_id,
            field_id=field_id,
        )

        require(
            field is not None,
            "Accessible farm or field not found.",
        )

        boundary = BoundaryRepository(
            self.session
        ).get_by_version(
            field_id,
            boundary_version,
        )

        require(
            boundary is not None,
            "Requested field boundary not found.",
        )

        profile = self.session.scalar(

            select(UnifiedFarmProfile).where(

                UnifiedFarmProfile.id == profile_id,

                UnifiedFarmProfile.field_boundary_id
                == boundary.id,

            )

        )

        require(
            profile is not None,
            "Accessible saved farm profile not found.",
        )

        started_at = self.session.scalar(
            text("SELECT clock_timestamp()")
        )

        draft = restore_saved_profile(
            self.session,
            profile,
        )

        require(
            draft.identity.farm_id == farm_id
            and draft.identity.field_id == field_id
            and draft.identity.field_boundary_id == boundary.id
            and draft.identity.boundary_version == boundary_version,
            "Saved profile identity mismatch.",
        )

        report = assess_profile_readiness(
            draft
        )

        require(
            report.prediction_performed is False
            and report.crop_recommendations_generated is False
            and report.external_acquisition_performed is False,
            "Unexpected analytical execution.",
        )

        report_payload = report.model_dump(
            mode="json"
        )

        report_sha256 = canonical_sha256(
            report_payload
        )

        observation_manifest = {

            item.observation_id: item

            for item in draft.observation_evidence()

        }

        context_manifest = {

            item.reference_id

            for section in draft.sections

            for item in section.context_references

        }

        prepared = []

        for assessment in report.assessments:

            require(
                assessment.service_code == "climate"
                or assessment.status != "ready",
                "Unsupported decision readiness.",
            )

            evidence_roles = {}

            evidence_explanations = {}

            for check in assessment.checks:

                require(
                    set(check.context_reference_ids)
                    <= context_manifest,
                    "Unknown decision context reference.",
                )

                for identifier in check.observation_ids:

                    reference = (
                        observation_manifest.get(
                            identifier
                        )
                    )

                    require(
                        reference is not None,
                        "Unknown decision observation.",
                    )

                    require(
                        reference.field_boundary_id
                        == boundary.id,
                        "Cross-boundary decision evidence.",
                    )

                    require(
                        reference.disposition == "usable",
                        "Non-usable supporting evidence.",
                    )

                    role = (
                        "supporting"
                        if check.status == "available"
                        else "limiting"
                    )

                    previous = evidence_roles.get(
                        identifier
                    )

                    if previous == "limiting":

                        role = "limiting"

                    evidence_roles[identifier] = role

                    evidence_explanations.setdefault(
                        identifier,
                        [],
                    ).append(
                        f"{check.code}: {check.explanation}"
                    )

            prepared.append((
                assessment,
                evidence_roles,
                evidence_explanations,
            ))

        finished_at = self.session.scalar(
            text("SELECT clock_timestamp()")
        )

        with self.session.begin_nested():

            run = AnalysisRun(

                profile_id=profile.id,

                service_code=SERVICE_CODE,

                method_name=METHOD_NAME,

                method_type="rule_based",

                method_version=report.policy_version,

                status="succeeded",

                created_at=started_at,

                updated_at=finished_at,

                started_at=started_at,

                finished_at=finished_at,

                input_parameters={
                    "profile_id": str(profile.id),
                    "profile_version": profile.version,
                    "field_boundary_id": str(boundary.id),
                    "boundary_version": boundary_version,
                    "profile_cutoff": (
                        profile.as_of.isoformat()
                    ),
                },

                feature_snapshot={
                    "result_type": "decision_readiness",
                    "report_sha256": report_sha256,
                    "report": report_payload,
                },

                execution_metadata={
                    "persistence_version": (
                        PERSISTENCE_VERSION
                    ),
                    "assessment_count": len(
                        report.assessments
                    ),
                    "prediction_performed": False,
                    "recommendations_generated": False,
                    "external_acquisition_performed": False,
                },

                limitations=(
                    "Evidence readiness assessment only. "
                    "No crop ranking, ML prediction, "
                    "irrigation prescription or hazard "
                    "recommendation has been produced."
                ),

            )

            self.session.add(run)

            self.session.flush()

            for (
                assessment,
                evidence_roles,
                evidence_explanations,
            ) in prepared:

                result = DecisionResult(

                    analysis_run_id=run.id,

                    profile_id=profile.id,

                    result_code=(
                        f"readiness_{assessment.service_code}"
                    ),

                    category=assessment.service_code,

                    title=(
                        assessment.service_code.replace(
                            "_",
                            " ",
                        ).title()
                        + " Readiness"
                    ),

                    status=(
                        "available"
                        if assessment.status == "ready"
                        else "insufficient_data"
                    ),

                    crop_id=None,

                    score=None,

                    score_label=None,

                    rank=None,

                    confidence_level="unknown",

                    confidence_basis=None,

                    summary=(
                        "Evidence readiness: "
                        + assessment.status
                    ),

                    explanation=(
                        assessment.analysis_scope
                    ),

                    limitations="\n".join(
                        assessment.limitations
                    ),

                    valid_until=None,

                    result_payload={
                        "result_type": "decision_readiness",
                        "policy_version": report.policy_version,
                        "readiness": assessment.status,
                        "profile_cutoff": (
                            profile.as_of.isoformat()
                        ),
                        "report_sha256": report_sha256,
                        "assessment": (
                            assessment.model_dump(
                                mode="json"
                            )
                        ),
                        "prediction_performed": False,
                        "recommendation_generated": False,
                    },

                    explanation_details={
                        "required_checks": [
                            check.code
                            for check in assessment.checks
                        ],
                        "unmet_requirements": [
                            check.code
                            for check in assessment.checks
                            if check.status != "available"
                        ],
                        "linked_observation_count": len(
                            evidence_roles
                        ),
                    },

                )

                self.session.add(result)

                self.session.flush()

                links = []

                for identifier, role in (
                    evidence_roles.items()
                ):

                    links.append(

                        DecisionEvidence(

                            decision_result_id=result.id,

                            profile_id=profile.id,

                            observation_id=identifier,

                            evidence_role=role,

                            explanation="\n".join(
                                evidence_explanations[
                                    identifier
                                ]
                            ),

                        )

                    )

                self.session.add_all(links)

            self.session.flush()

        return run
