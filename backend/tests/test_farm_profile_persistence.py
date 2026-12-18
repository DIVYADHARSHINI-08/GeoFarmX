"""Unified Farm Profile persistence policy tests."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileObservationEvidence,
    ProfileSection,
    UnifiedFarmProfileDraft,
)

from app.services.farm_profile.profile_persistence import (
    build_evidence_manifest,
    evidence_role,
    prepare_profile_storage,
)


NOW = datetime(
    2026, 12, 18,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()


def reference(**overrides):

    values = {

        "observation_id": uuid4(),

        "field_boundary_id": BOUNDARY_ID,

        "acquisition_id": uuid4(),

        "source_code": "soilgrids_global",

        "variable_code": "phh2o",

        "evidence_type": "model_prediction",

        "temporal_kind": "static",

        "spatial_support": "grid_cell",

        "value_status": "present",

        "quality_status": "warning",

        "disposition": "usable",

        "available_at": NOW,

        "unit": "pH",

    }

    values.update(overrides)

    return ProfileObservationEvidence(
        **values
    )


def make_draft(*observations):

    sections = []

    for name in EXPECTED_SECTIONS:

        items = (
            list(observations)
            if name == "soil"
            else []
        )

        has_usable = any(
            item.disposition == "usable"
            for item in items
        )

        sections.append(
            ProfileSection(
                name=name,

                status=(
                    "available"
                    if has_usable
                    else "no_data"
                ),

                observations=items,

                limitations=[
                    "Synthetic test context."
                ],
            )
        )

    return UnifiedFarmProfileDraft(

        identity=ProfileIdentity(
            farm_id=uuid4(),
            field_id=uuid4(),
            field_boundary_id=BOUNDARY_ID,
            boundary_version=1,
            area_m2=10000,
            geometry_sha256="a" * 64,
        ),

        as_of=NOW,

        sections=sections,
    )


def test_usable_static_evidence_is_primary():

    assert evidence_role(
        reference()
    ) == "primary"


def test_historical_evidence_role():

    item = reference(
        temporal_kind="observation",
        valid_from=NOW - timedelta(days=2),
        valid_to=NOW - timedelta(days=1),
    )

    assert evidence_role(
        item
    ) == "historical"


def test_valid_forecast_evidence_role():

    item = reference(
        temporal_kind="forecast",
        issued_at=NOW - timedelta(hours=1),
        valid_from=NOW,
        valid_to=NOW + timedelta(hours=1),
    )

    assert evidence_role(
        item
    ) == "primary"


def test_reference_only_evidence_is_not_primary():

    item = reference(
        disposition="reference_only",
        reason="Superseded evidence.",
    )

    assert evidence_role(
        item
    ) == "supporting"


def test_missing_evidence_is_not_primary():

    item = reference(
        disposition="missing",
        value_status="missing",
        reason="Provider data unavailable.",
    )

    assert evidence_role(
        item
    ) == "supporting"


def test_excluded_evidence_is_not_primary():

    item = reference(
        disposition="excluded",
        reason="Source not eligible.",
    )

    assert evidence_role(
        item
    ) == "supporting"


def test_all_evidence_dispositions_preserved():

    draft = make_draft(

        reference(),

        reference(
            disposition="reference_only",
            reason="Superseded.",
        ),

        reference(
            disposition="missing",
            value_status="missing",
            reason="Unavailable.",
        ),

        reference(
            disposition="excluded",
            reason="Not eligible.",
        ),

    )

    manifest = build_evidence_manifest(
        draft
    )

    assert len(manifest) == 4

    assert {
        row["disposition"]
        for row in manifest
    } == {
        "usable",
        "reference_only",
        "missing",
        "excluded",
    }


def test_manifest_preserves_observation_identity():

    item = reference()

    draft = make_draft(item)

    manifest = build_evidence_manifest(
        draft
    )

    assert manifest[0]["observation_id"] == (
        str(item.observation_id)
    )

    assert manifest[0]["field_boundary_id"] == (
        str(BOUNDARY_ID)
    )

    assert manifest[0]["section"] == "soil"


def test_manifest_preserves_nonusable_reason():

    item = reference(
        disposition="reference_only",
        reason="Expired evidence.",
    )

    draft = make_draft(item)

    manifest = build_evidence_manifest(
        draft
    )

    assert manifest[0]["reason"] == (
        "Expired evidence."
    )


def test_manifest_does_not_copy_raw_values():

    manifest = build_evidence_manifest(
        make_draft(reference())
    )

    assert "numeric_value" not in manifest[0]

    assert "text_value" not in manifest[0]


def test_storage_payload_preserves_boundary():

    payload = prepare_profile_storage(
        make_draft(reference())
    )

    assert payload["field_boundary_id"] == (
        BOUNDARY_ID
    )


def test_incomplete_profile_is_partial():

    payload = prepare_profile_storage(
        make_draft(reference())
    )

    assert payload["status"] == "partial"


def test_decision_readiness_not_assumed():

    payload = prepare_profile_storage(
        make_draft(reference())
    )

    assert payload["quality_summary"][
        "decision_readiness_assessed"
    ] is False


def test_evidence_manifest_count():

    payload = prepare_profile_storage(
        make_draft(
            reference(),
            reference(),
        )
    )

    quality = payload["quality_summary"]

    assert quality["linked_observation_count"] == 2

    assert len(
        quality["evidence_manifest"]
    ) == 2


def test_storage_payload_not_mutating_draft():

    draft = make_draft(reference())

    prepare_profile_storage(draft)

    assert "evidence_manifest" not in (
        draft.quality_summary()
    )


def test_duplicate_observation_rejected():

    item = reference()

    with pytest.raises(ValueError):

        make_draft(
            item,
            item,
        )
