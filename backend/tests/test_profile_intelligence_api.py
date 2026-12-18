"""Unified Farm Profile API regression tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import (
    locations,
    profile_intelligence as api,
)


BOUNDARY_ID = uuid4()
PROFILE_ID = uuid4()
FARM_ID = uuid4()
FIELD_ID = uuid4()

NOW = datetime.now(timezone.utc)


def header():

    return {
        "id": PROFILE_ID,
        "field_boundary_id": BOUNDARY_ID,
        "version": 1,
        "schema_version": "unified_farm_profile_v1",
        "generation_version": "farm_profile_engine_v1",
        "status": "partial",
        "as_of": NOW,
        "created_at": NOW,
    }


def make_profile():

    sections = {
        name: {
            "status": "no_data",
            "data": {
                "asset_reference": "internal-only",
            },
            "source_codes": [],
            "context_references": [],
            "evidence_counts": {
                "linked": 0,
                "usable": 0,
                "reference_only": 0,
                "missing": 0,
                "excluded": 0,
            },
            "limitations": [
                "Synthetic test context."
            ],
        }
        for name in api.EXPECTED_SECTIONS
    }

    location = {
        **sections["location"],
        "identity": {
            "farm_id": str(FARM_ID),
            "field_id": str(FIELD_ID),
            "field_boundary_id": str(BOUNDARY_ID),
            "boundary_version": 1,
            "area_m2": 10000,
            "geometry_sha256": "a" * 64,
            "srid": 4326,
        },
    }

    return SimpleNamespace(
        **header(),

        location_context=location,

        agricultural_context=sections[
            "agricultural"
        ],

        environmental_summary={
            name: section
            for name, section in sections.items()
            if name not in (
                "location",
                "agricultural",
            )
        },

        quality_summary={
            "section_count": 8,
            "available_section_count": 0,
            "section_status": {
                name: "no_data"
                for name in api.EXPECTED_SECTIONS
            },
            "linked_observation_count": 0,
            "usable_observation_count": 0,
            "reference_only_observation_count": 0,
            "missing_observation_count": 0,
            "excluded_observation_count": 0,
            "quality_status_counts": {},
            "decision_readiness_assessed": False,
            "interpretation": "Synthetic test profile.",
            "evidence_manifest": [],
        },
    )


@pytest.fixture
def context():

    app = FastAPI()

    app.include_router(locations.router)

    session = MagicMock()

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    app.dependency_overrides[
        api.get_profile_boundary
    ] = lambda: BOUNDARY_ID

    session.scalar.return_value = make_profile()

    session.execute.return_value.mappings.return_value.all.return_value = [
        header()
    ]

    endpoint = (
        f"/farms/{FARM_ID}/fields/{FIELD_ID}"
        "/location/intelligence/profiles"
    )

    with TestClient(app) as client:

        yield client, session, endpoint


def test_profile_history(context):

    client, session, endpoint = context

    response = client.get(endpoint)

    assert response.status_code == 200

    assert len(
        response.json()["items"]
    ) == 1

    assert response.json()["items"][0]["version"] == 1


def test_latest_profile(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + "/latest"
    )

    assert response.status_code == 200

    assert len(
        response.json()["sections"]
    ) == 8


def test_specific_profile(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + f"/{PROFILE_ID}"
    )

    assert response.status_code == 200

    assert response.json()["id"] == str(PROFILE_ID)


def test_unknown_profile(context):

    client, session, endpoint = context

    session.scalar.return_value = None

    response = client.get(
        endpoint + f"/{uuid4()}"
    )

    assert response.status_code == 404


def test_empty_profile_history(context):

    client, session, endpoint = context

    session.execute.return_value.mappings.return_value.all.return_value = []

    response = client.get(endpoint)

    assert response.status_code == 200

    assert response.json()["items"] == []


def test_empty_evidence_page(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + f"/{PROFILE_ID}/evidence"
    )

    assert response.status_code == 200

    assert response.json()["total"] == 0


def test_internal_metadata_hidden(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + "/latest"
    )

    assert "asset_reference" not in response.text

    assert "evidence_manifest" not in response.text


def test_snapshot_semantics(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + "/latest"
    )

    assert response.json()["snapshot_only"] is True

    assert response.json()["quality_summary"][
        "decision_readiness_assessed"
    ] is False


def test_private_response_not_cached(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + "/latest"
    )

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_pagination_limit(context):

    client, session, endpoint = context

    response = client.get(
        endpoint,
        params={"limit": 101},
    )

    assert response.status_code == 422


def test_negative_offset_rejected(context):

    client, session, endpoint = context

    response = client.get(
        endpoint,
        params={"offset": -1},
    )

    assert response.status_code == 422


def test_invalid_evidence_section(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + f"/{PROFILE_ID}/evidence",
        params={
            "section": "invalid_section"
        },
    )

    assert response.status_code == 422


def test_invalid_disposition(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + f"/{PROFILE_ID}/evidence",
        params={
            "disposition": "invalid_status"
        },
    )

    assert response.status_code == 422


def test_profile_query_is_boundary_scoped(context):

    client, session, endpoint = context

    response = client.get(
        endpoint + f"/{PROFILE_ID}"
    )

    assert response.status_code == 200

    statement = session.scalar.call_args.args[0]

    parameters = statement.compile().params

    assert BOUNDARY_ID in parameters.values()

    assert PROFILE_ID in parameters.values()


def test_invalid_stored_boundary_rejected(context):

    client, session, endpoint = context

    profile = make_profile()

    profile.location_context["identity"][
        "field_boundary_id"
    ] = str(uuid4())

    session.scalar.return_value = profile

    response = client.get(
        endpoint + "/latest"
    )

    assert response.status_code == 503


def test_registered_profile_routes():

    from app.main import app

    paths = app.openapi()["paths"]

    profile_paths = [
        path
        for path in paths
        if "/intelligence/profiles" in path
    ]

    assert len(profile_paths) == 4
