"""Transaction-safe and versioned Unified Farm Profile persistence."""

import json

from sqlalchemy import func, select, text

from app.models import (
    UnifiedFarmProfile,
    ProfileObservation,
)

from app.repositories.field_repository import (
    FieldRepository,
)

from app.services.farm_profile.profile_contract import (
    UnifiedFarmProfileDraft,
)

from app.services.farm_profile.profile_fusion import (
    build_current_profile,
)


PERSISTENCE_VERSION = "farm_profile_persistence_v1"


class ProfilePersistenceError(RuntimeError):
    """Unified Farm Profile persistence failed."""


def require(condition, message):

    if not condition:

        raise ProfilePersistenceError(message)


def evidence_role(reference):

    """
    Database evidence roles must not be interpreted
    as evidence eligibility.

    Non-usable observations are retained only for
    traceability and audit purposes.
    """

    if reference.disposition != "usable":

        return "supporting"

    if reference.temporal_kind == "observation":

        return "historical"

    return "primary"


def build_evidence_manifest(draft):

    manifest = []

    seen = set()

    for section in draft.sections:

        for reference in section.observations:

            require(
                reference.observation_id not in seen,
                "Duplicate profile observation.",
            )

            require(
                reference.field_boundary_id
                == draft.identity.field_boundary_id,
                "Cross-boundary evidence is prohibited.",
            )

            seen.add(
                reference.observation_id
            )

            manifest.append({
                "section": section.name,

                "evidence_role": evidence_role(
                    reference
                ),

                **reference.model_dump(
                    mode="json"
                ),
            })

    manifest.sort(
        key=lambda item: (
            item["section"],
            item["source_code"],
            item["variable_code"],
            item["observation_id"],
        )
    )

    return manifest


def prepare_profile_storage(draft):

    """
    Prepare an independently validated storage payload.

    The evidence manifest preserves screening metadata.
    Original environmental numeric values are not copied
    into the manifest.
    """

    validated = UnifiedFarmProfileDraft.model_validate(
        draft.model_dump()
    )

    payload = validated.storage_payload()

    manifest = build_evidence_manifest(
        validated
    )

    quality = dict(
        payload["quality_summary"]
    )

    require(
        len(manifest)
        == quality["linked_observation_count"],
        "Profile evidence count mismatch.",
    )

    quality["persistence_version"] = (
        PERSISTENCE_VERSION
    )

    quality["evidence_manifest"] = manifest

    quality["evidence_role_policy"] = {

        "primary": (
            "Usable static evidence or valid forecast evidence."
        ),

        "historical": (
            "Usable historical environmental observations."
        ),

        "supporting": (
            "Non-usable evidence preserved for traceability only."
        ),

        "eligibility_rule": (
            "Only observations classified as usable "
            "may support subsequent decision evaluation."
        ),

    }

    quality["decision_readiness_assessed"] = False

    payload["quality_summary"] = quality

    all_sections_available = all(
        section.status == "available"
        for section in validated.sections
    )

    payload["status"] = (
        "draft"
        if all_sections_available
        else "partial"
    )

    payload["notes"] = (
        "Versioned environmental intelligence snapshot. "
        "Evidence availability is not agricultural "
        "decision readiness. "
        "Non-usable evidence is retained for audit only."
    )

    json.dumps(
        payload,
        default=str,
        allow_nan=False,
    )

    return payload


class FarmProfilePersistenceService:

    """
    Create versioned profiles without modifying
    existing profile snapshots.

    The caller controls transaction commit and rollback.
    """

    def __init__(self, session):

        self.session = session

    def create(
        self,
        *,
        owner_id,
        farm_id,
        field_id,
        boundary_version=None,
    ):

        require(
            self.session.in_transaction(),
            "Profile creation requires an explicit transaction.",
        )

        isolation = self.session.scalar(
            text("SHOW transaction_isolation")
        )

        require(
            isolation == "repeatable read",
            "Profile creation requires repeatable-read isolation.",
        )

        transaction_read_only = (
            self.session.scalar(
                text("SHOW transaction_read_only")
            )
        )

        require(
            transaction_read_only == "off",
            "Profile creation requires a writable transaction.",
        )

        if boundary_version is not None:

            require(
                isinstance(boundary_version, int)
                and not isinstance(boundary_version, bool)
                and boundary_version >= 1,
                "Invalid boundary version.",
            )

        # Serialize profile creation attempts for this field.

        field = FieldRepository(
            self.session
        ).get_owned(
            owner_id=owner_id,
            farm_id=farm_id,
            field_id=field_id,
            for_update=True,
        )

        require(
            field is not None,
            "Accessible farm or field not found.",
        )

        draft = build_current_profile(
            self.session,
            owner_id=owner_id,
            farm_id=farm_id,
            field_id=field_id,
            boundary_version=boundary_version,
        )

        boundary_id = (
            draft.identity.field_boundary_id
        )

        payload = prepare_profile_storage(
            draft
        )

        # Database uniqueness also prevents duplicate
        # versions during concurrent creation attempts.

        previous_version = self.session.scalar(
            select(
                func.coalesce(
                    func.max(
                        UnifiedFarmProfile.version
                    ),
                    0,
                )
            ).where(
                UnifiedFarmProfile.field_boundary_id
                == boundary_id
            )
        )

        next_version = int(
            previous_version
        ) + 1

        profile = UnifiedFarmProfile(
            version=next_version,
            **payload,
        )

        self.session.add(profile)

        self.session.flush()

        links = []

        for reference in draft.observation_evidence():

            links.append(
                ProfileObservation(
                    profile_id=profile.id,

                    observation_id=(
                        reference.observation_id
                    ),

                    field_boundary_id=boundary_id,

                    evidence_role=evidence_role(
                        reference
                    ),
                )
            )

        self.session.add_all(links)

        self.session.flush()

        stored_count = self.session.scalar(
            select(
                func.count(
                    ProfileObservation.id
                )
            ).where(
                ProfileObservation.profile_id
                == profile.id
            )
        )

        require(
            stored_count == len(links),
            "Stored profile evidence count mismatch.",
        )

        return profile
