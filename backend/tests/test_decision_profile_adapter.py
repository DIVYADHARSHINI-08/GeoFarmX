"""Tests for reconstruction of saved decision input profiles."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileContextReference,
    ProfileObservationEvidence,
    ProfileSection,
    UnifiedFarmProfileDraft,
)

from app.services.farm_profile.profile_persistence import (
    prepare_profile_storage,
    evidence_role,
)

from app.services.geo_decision.profile_adapter import (
    DecisionProfileError,
    restore_profile_snapshot,
)

from app.services.geo_decision.readiness_engine import (
    assess_profile_readiness,
)


CUTOFF = datetime(
    2025, 12, 31,
    tzinfo=timezone.utc,
)


def make_stored_profile():

    identity = ProfileIdentity(
        farm_id=uuid4(),
        field_id=uuid4(),
        field_boundary_id=uuid4(),
        boundary_version=1,
        geometry_sha256="a" * 64,
        area_m2=10000,
    )

    observation = ProfileObservationEvidence(
        observation_id=uuid4(),
        field_boundary_id=identity.field_boundary_id,
        acquisition_id=uuid4(),
        source_code="fao_gaez_v5",
        variable_code="gaez_suitability_index",
        evidence_type="derived_indicator",
        temporal_kind="observation",
        spatial_support="regional",
        value_status="present",
        quality_status="warning",
        disposition="usable",
        available_at=CUTOFF - timedelta(days=1),
        valid_from=CUTOFF - timedelta(days=2),
        valid_to=CUTOFF - timedelta(days=1),
        unit="1",
    )

    location = ProfileSection(
        name="location",
        status="available",
        data={"area_m2": 10000},
        context_references=[
            ProfileContextReference(
                reference_type="boundary_record",
                reference_id=identity.field_boundary_id,
            )
        ],
    )

    agriculture = ProfileSection(

        name="agricultural",

        status="partial",

        observations=[observation],

        data={
            "gaez_suitability": {
                "scenarios": [
                    {
                        "observation_id": str(
                            observation.observation_id
                        ),
                        "crop_code": "CSV",
                        "suitability_index": 72.58,
                        "valid_area_fraction": 1.0,
                        "source_generation_pinned": True,
                        "decision_readiness_assessed": False,
                    }
                ]
            },
            "cultivation_records": [],
        },

        limitations=[
            "Historical regional model evidence."
        ],

    )

    sections = []

    for name in EXPECTED_SECTIONS:

        if name == "location":

            sections.append(location)

        elif name == "agricultural":

            sections.append(agriculture)

        else:

            sections.append(
                ProfileSection(
                    name=name,
                    status="no_data",
                    limitations=[
                        "No synthetic test evidence."
                    ],
                )
            )

    draft = UnifiedFarmProfileDraft(
        identity=identity,
        as_of=CUTOFF,
        sections=sections,
    )

    payload = prepare_profile_storage(
        draft
    )

    profile = SimpleNamespace(
        id=uuid4(),
        version=1,
        **deepcopy(payload),
    )

    links = [

        SimpleNamespace(
            profile_id=profile.id,
            observation_id=observation.observation_id,
            field_boundary_id=identity.field_boundary_id,
            evidence_role=evidence_role(observation),
        )

    ]

    return profile, links, draft


def test_complete_snapshot_reconstruction():

    profile, links, original = (
        make_stored_profile()
    )

    restored = restore_profile_snapshot(
        profile,
        links,
    )

    assert restored.identity == original.identity

    assert restored.as_of == original.as_of

    assert restored.storage_payload() == (
        original.storage_payload()
    )


def test_readiness_reproducibility():

    profile, links, original = (
        make_stored_profile()
    )

    restored = restore_profile_snapshot(
        profile,
        links,
    )

    first = assess_profile_readiness(
        original
    )

    second = assess_profile_readiness(
        restored
    )

    assert first.model_dump(
        mode="json"
    ) == second.model_dump(
        mode="json"
    )


def test_original_profile_not_modified():

    profile, links, _ = (
        make_stored_profile()
    )

    original = deepcopy(
        vars(profile)
    )

    restore_profile_snapshot(
        profile,
        links,
    )

    assert vars(profile) == original


def test_missing_database_relationship_rejected():

    profile, links, _ = (
        make_stored_profile()
    )

    with pytest.raises(DecisionProfileError):

        restore_profile_snapshot(
            profile,
            [],
        )


def test_unexpected_database_relationship_rejected():

    profile, links, _ = (
        make_stored_profile()
    )

    additional = deepcopy(links[0])

    additional.observation_id = uuid4()

    links.append(additional)

    with pytest.raises(DecisionProfileError):

        restore_profile_snapshot(
            profile,
            links,
        )


@pytest.mark.parametrize(
    "tamper",
    [
        "missing_manifest",
        "invalid_manifest_type",
        "observation_count",
        "manifest_section",
        "manifest_evidence_role",
        "manifest_boundary",
        "database_profile_id",
        "database_boundary",
        "database_observation_id",
        "database_evidence_role",
        "snapshot_boundary",
        "missing_environmental_section",
        "unexpected_environmental_section",
        "section_evidence_count",
        "section_source_identity",
        "quality_summary",
        "invalid_profile_version",
        "invalid_profile_id",
    ],
)
def test_inconsistent_profile_rejected(tamper):

    profile, links, _ = (
        make_stored_profile()
    )

    quality = profile.quality_summary

    manifest = quality["evidence_manifest"]

    if tamper == "missing_manifest":

        quality.pop("evidence_manifest")

    elif tamper == "invalid_manifest_type":

        quality["evidence_manifest"] = {}

    elif tamper == "observation_count":

        quality["linked_observation_count"] = 999

    elif tamper == "manifest_section":

        manifest[0]["section"] = "unknown"

    elif tamper == "manifest_evidence_role":

        manifest[0]["evidence_role"] = "invalid"

    elif tamper == "manifest_boundary":

        manifest[0]["field_boundary_id"] = str(uuid4())

    elif tamper == "database_profile_id":

        links[0].profile_id = uuid4()

    elif tamper == "database_boundary":

        links[0].field_boundary_id = uuid4()

    elif tamper == "database_observation_id":

        links[0].observation_id = uuid4()

    elif tamper == "database_evidence_role":

        links[0].evidence_role = "invalid"

    elif tamper == "snapshot_boundary":

        profile.location_context[
            "identity"
        ]["field_boundary_id"] = str(uuid4())

    elif tamper == "missing_environmental_section":

        profile.environmental_summary.pop("soil")

    elif tamper == "unexpected_environmental_section":

        profile.environmental_summary[
            "unknown"
        ] = {}

    elif tamper == "section_evidence_count":

        profile.agricultural_context[
            "evidence_counts"
        ]["usable"] = 999

    elif tamper == "section_source_identity":

        profile.agricultural_context[
            "source_codes"
        ] = ["unrelated_source"]

    elif tamper == "quality_summary":

        quality["usable_observation_count"] = 999

    elif tamper == "invalid_profile_version":

        profile.version = 0

    elif tamper == "invalid_profile_id":

        profile.id = "invalid"

    with pytest.raises(
        (
            DecisionProfileError,
            ValidationError,
        )
    ):

        restore_profile_snapshot(
            profile,
            links,
        )


def test_duplicate_manifest_observation_rejected():

    profile, links, _ = (
        make_stored_profile()
    )

    manifest = profile.quality_summary[
        "evidence_manifest"
    ]

    manifest.append(
        deepcopy(manifest[0])
    )

    profile.quality_summary[
        "linked_observation_count"
    ] = 2

    with pytest.raises(DecisionProfileError):

        restore_profile_snapshot(
            profile,
            links,
        )


def test_future_evidence_rejected():

    profile, links, _ = (
        make_stored_profile()
    )

    manifest = profile.quality_summary[
        "evidence_manifest"
    ]

    manifest[0]["available_at"] = (
        CUTOFF + timedelta(days=1)
    ).isoformat()

    with pytest.raises(ValidationError):

        restore_profile_snapshot(
            profile,
            links,
        )


def test_recommendation_safety_preserved():

    profile, links, _ = (
        make_stored_profile()
    )

    restored = restore_profile_snapshot(
        profile,
        links,
    )

    report = assess_profile_readiness(
        restored
    )

    assert report.crop_recommendations_generated is False

    assert report.prediction_performed is False

    assert report.external_acquisition_performed is False
