"""Restore validated farm profile snapshots for decision analysis."""

from uuid import UUID

from sqlalchemy import select

from app.models import (
    UnifiedFarmProfile,
    ProfileObservation,
)

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileSection,
    ProfileObservationEvidence,
    UnifiedFarmProfileDraft,
)

from app.services.farm_profile.profile_persistence import (
    evidence_role,
)

from app.services.geo_decision.readiness_engine import (
    assess_profile_readiness,
)


class DecisionProfileError(RuntimeError):

    """Stored profile is unsuitable for decision evaluation."""


def require(condition, message):

    if not condition:
        raise DecisionProfileError(message)


def restore_profile_snapshot(profile, stored_links):

    """
    Reconstruct a validated draft from a saved profile.

    The original profile snapshot and its stored evidence
    classifications are preserved.

    This function performs no database or external requests.
    """

    require(
        isinstance(profile.id, UUID),
        "Invalid saved profile identity.",
    )

    require(
        isinstance(profile.version, int)
        and not isinstance(profile.version, bool)
        and profile.version >= 1,
        "Invalid saved profile version.",
    )

    quality = profile.quality_summary

    require(
        isinstance(quality, dict),
        "Invalid profile quality summary.",
    )

    manifest = quality.get("evidence_manifest")

    require(
        isinstance(manifest, list),
        "Stored evidence manifest is unavailable.",
    )

    require(
        len(manifest)
        == quality.get("linked_observation_count"),
        "Stored evidence count mismatch.",
    )

    location = dict(profile.location_context)

    identity = ProfileIdentity.model_validate(
        location.pop("identity")
    )

    require(
        identity.field_boundary_id
        == profile.field_boundary_id,
        "Stored boundary identity mismatch.",
    )

    expected_environmental = (
        set(EXPECTED_SECTIONS)
        - {"location", "agricultural"}
    )

    require(
        set(profile.environmental_summary)
        == expected_environmental,
        "Stored environmental sections mismatch.",
    )

    snapshots = {
        "location": location,

        "agricultural": profile.agricultural_context,

        **profile.environmental_summary,
    }

    grouped = {
        name: []
        for name in EXPECTED_SECTIONS
    }

    expected_links = {}

    for row in manifest:

        require(
            isinstance(row, dict),
            "Invalid evidence manifest entry.",
        )

        values = dict(row)

        section_name = values.pop(
            "section",
            None,
        )

        stored_role = values.pop(
            "evidence_role",
            None,
        )

        require(
            section_name in grouped,
            "Unknown evidence section.",
        )

        reference = (
            ProfileObservationEvidence.model_validate(
                values
            )
        )

        require(
            reference.field_boundary_id
            == identity.field_boundary_id,
            "Cross-boundary manifest evidence.",
        )

        require(
            reference.observation_id
            not in expected_links,
            "Duplicate manifest observation.",
        )

        require(
            stored_role == evidence_role(reference),
            "Stored evidence role mismatch.",
        )

        expected_links[
            reference.observation_id
        ] = stored_role

        grouped[section_name].append(
            reference
        )

    stored_links = list(stored_links)

    require(
        len(stored_links) == len(expected_links),
        "Profile evidence relationship count mismatch.",
    )

    actual_links = {}

    for link in stored_links:

        require(
            link.profile_id == profile.id,
            "Cross-profile database evidence link.",
        )

        require(
            link.field_boundary_id
            == identity.field_boundary_id,
            "Cross-boundary database evidence link.",
        )

        require(
            link.observation_id not in actual_links,
            "Duplicate database evidence link.",
        )

        actual_links[
            link.observation_id
        ] = link.evidence_role

    require(
        expected_links == actual_links,
        "Manifest and database relationships differ.",
    )

    sections = []

    for name in EXPECTED_SECTIONS:

        snapshot = snapshots[name]

        require(
            isinstance(snapshot, dict),
            f"Invalid section snapshot: {name}.",
        )

        section = ProfileSection(

            name=name,

            status=snapshot["status"],

            data=snapshot["data"],

            observations=grouped[name],

            context_references=(
                snapshot["context_references"]
            ),

            limitations=snapshot["limitations"],

        )

        require(
            section.evidence_counts()
            == snapshot["evidence_counts"],
            f"Evidence count mismatch for {name}.",
        )

        require(
            section.to_snapshot() == snapshot,
            f"Snapshot reconstruction mismatch for {name}.",
        )

        sections.append(section)

    draft = UnifiedFarmProfileDraft(

        identity=identity,

        as_of=profile.as_of,

        schema_version=profile.schema_version,

        generation_version=profile.generation_version,

        sections=sections,

    )

    calculated_quality = draft.quality_summary()

    for key, value in calculated_quality.items():

        require(
            quality.get(key) == value,
            f"Profile quality mismatch: {key}.",
        )

    return draft


def restore_saved_profile(
    session,
    profile: UnifiedFarmProfile,
):

    """
    Restore a trusted profile already loaded by the caller.

    The caller is responsible for ownership authorization
    and database transaction management.
    """

    require(
        session.in_transaction(),
        "Decision evaluation requires an active transaction.",
    )

    require(
        isinstance(profile, UnifiedFarmProfile),
        "Expected a stored Unified Farm Profile.",
    )

    with session.no_autoflush:

        links = session.scalars(

            select(ProfileObservation).where(

                ProfileObservation.profile_id
                == profile.id

            )

        ).all()

    return restore_profile_snapshot(
        profile,
        links,
    )


def assess_saved_profile(
    session,
    profile: UnifiedFarmProfile,
):

    """
    Assess an existing authorized profile without modifying it.
    """

    draft = restore_saved_profile(
        session,
        profile,
    )

    return assess_profile_readiness(
        draft
    )
