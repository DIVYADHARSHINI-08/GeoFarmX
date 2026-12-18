"""Read-only Agricultural Intelligence API integration tests."""

import os

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import text

from app.db.session import get_session_factory

from app.api.v1 import agriculture_intelligence as api


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_DATABASE_TESTS") != "1",
    reason="PostgreSQL integration tests require explicit approval.",
)


FARM_ID = UUID(
    "f5371ed7-f0bb-445b-9c85-273e12124d34"
)

FIELD_ID = UUID(
    "9cae7680-c389-49ad-802d-9a251d8e8e85"
)

BOUNDARY_ID = UUID(
    "bf306e75-563a-4e30-b215-8892e7a4b7b7"
)


EXPECTED = {
    "CSV": 93.39,
    "SOY": 47.77746937605891,
    "ALF": 36.11006128726238,
}


def endpoint(
    farm_id=FARM_ID,
    field_id=FIELD_ID,
):

    return (
        f"/farms/{farm_id}/fields/{field_id}"
        "/location/intelligence/agriculture/acquisitions"
    )


def database_snapshot(factory):

    with factory() as session:

        return dict(

            session.execute(
                text("""
                    SELECT

                        (
                            SELECT COUNT(*)
                            FROM data_acquisitions
                            WHERE source_code_snapshot = 'fao_gaez_v5'
                        ) AS acquisitions,

                        (
                            SELECT COUNT(*)
                            FROM environmental_observations
                            WHERE variable_code_snapshot
                                = 'gaez_suitability_index'
                        ) AS observations

                """)
            ).mappings().one()

        )


@pytest.fixture
def context():

    factory = get_session_factory()

    baseline = database_snapshot(
        factory
    )

    with factory() as session:

        owner_id = session.scalar(

            text("""
                SELECT owner_id
                FROM farms
                WHERE id = :farm_id
            """),

            {"farm_id": FARM_ID},

        )

        assert owner_id is not None

        rows = session.execute(

            text("""
                SELECT
                    id,
                    request_parameters ->> 'crop_code'
                        AS crop_code

                FROM data_acquisitions

                WHERE field_boundary_id = :boundary_id

                  AND source_code_snapshot = 'fao_gaez_v5'

                  AND status = 'succeeded'

                ORDER BY started_at DESC, id DESC
            """),

            {"boundary_id": BOUNDARY_ID},

        ).mappings().all()

    acquisitions = {}

    for row in rows:

        acquisitions.setdefault(
            row["crop_code"],
            row["id"],
        )

    assert set(EXPECTED).issubset(
        acquisitions
    ), "Real validation acquisitions are missing."

    app = FastAPI()

    app.include_router(

        api.router,

        prefix=(
            "/farms/{farm_id}/fields/{field_id}"
            "/location"
        ),

    )

    principal = SimpleNamespace(
        id=owner_id
    )

    def override_user():

        return principal

    def override_session():

        with factory() as session:

            yield session

    app.dependency_overrides[
        api.require_farmer
    ] = override_user

    app.dependency_overrides[
        api.get_auth_db
    ] = override_session

    try:

        with TestClient(app) as client:

            yield {

                "app": app,

                "client": client,

                "principal": principal,

                "acquisitions": acquisitions,

                "endpoint": endpoint(),

                "baseline": baseline,

            }

    finally:

        app.dependency_overrides.clear()

        assert database_snapshot(
            factory
        ) == baseline, (
            "Read-only agricultural requests "
            "changed database record counts."
        )


def history(context, **parameters):

    return context["client"].get(

        context["endpoint"],

        params={
            "boundary_version": 1,
            **parameters,
        },

    )


def observations(context, crop):

    acquisition_id = context[
        "acquisitions"
    ][crop]

    return context["client"].get(

        f'{context["endpoint"]}/'
        f"{acquisition_id}/observations",

        params={"boundary_version": 1},

    )


def provenance(context, crop):

    acquisition_id = context[
        "acquisitions"
    ][crop]

    return context["client"].get(

        f'{context["endpoint"]}/'
        f"{acquisition_id}/provenance",

        params={"boundary_version": 1},

    )


def test_agricultural_acquisition_history(context):

    response = history(context)

    assert response.status_code == 200

    records = response.json()

    assert len(records) >= 3

    crops = {
        row["crop_code"]
        for row in records
    }

    assert set(EXPECTED).issubset(crops)

    for record in records:

        assert record["field_boundary_id"] == str(
            BOUNDARY_ID
        )

        assert record["source_code"] == (
            "fao_gaez_v5"
        )


@pytest.mark.parametrize(
    "crop",
    ["CSV", "SOY", "ALF"],
)
def test_real_suitability_observation(
    context,
    crop,
):

    response = observations(
        context,
        crop,
    )

    assert response.status_code == 200

    rows = response.json()

    assert len(rows) == 1

    row = rows[0]

    assert row["crop_code"] == crop

    assert row["suitability_index"] == pytest.approx(
        EXPECTED[crop],
        abs=0.02,
    )

    assert row["value_status"] == "present"

    assert row["publishable"] is True

    assert row["reference_period"] == "2001-2020"

    assert row["management"] == "rainfed_low_input"

    assert row["climate_model"] == "AgERA5"

    assert row["valid_area_fraction"] == pytest.approx(
        1.0
    )

    assert row["native_cell_count"] == 4

    assert row["valid_cell_count"] == 4

    assert row["decision_readiness_assessed"] is False

    assert row["evidence_type"] == "derived_indicator"

    assert row["quality_status"] == "warning"

    assert row["summary"][
        "weighted_index_0_100"
    ] == pytest.approx(
        row["suitability_index"]
    )

    assert len(row["class_distribution"]) > 0


@pytest.mark.parametrize(
    "crop",
    ["CSV", "SOY", "ALF"],
)
def test_real_raster_provenance(
    context,
    crop,
):

    response = provenance(
        context,
        crop,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["crop_code"] == crop

    assert result["dataset_version"] == "GAEZ v5"

    assert result["source_generation_pinned"] is True

    assert result[
        "full_source_checksum_verified"
    ] is False

    assert result["native_crs"] == "EPSG:4326"

    assert result["resolution_degrees"] == pytest.approx(
        1 / 120
    )

    assert len(
        result["payload_sha256"]
    ) == 64

    assert len(result["assets"]) == 2

    indicators = {
        asset["indicator"]
        for asset in result["assets"]
    }

    assert indicators == {
        "class_index",
        "continuous_index",
    }

    for asset in result["assets"]:

        assert asset["generation"].isdigit()

        assert int(asset["generation"]) > 0

        assert asset["size_bytes"] > 0

        assert asset["provider_crc32c"]


def test_private_cache_protection(context):

    responses = [

        history(context),

        observations(context, "ALF"),

        provenance(context, "ALF"),

    ]

    for response in responses:

        assert response.status_code == 200

        assert response.headers[
            "Cache-Control"
        ] == "private, no-store"


def test_acquisition_pagination(context):

    first = history(
        context,
        limit=1,
        offset=0,
    )

    second = history(
        context,
        limit=1,
        offset=1,
    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert len(first.json()) == 1

    assert len(second.json()) == 1

    assert first.json()[0]["id"] != (
        second.json()[0]["id"]
    )


@pytest.mark.parametrize(
    "limit",
    [0, 101],
)
def test_invalid_pagination_limit(
    context,
    limit,
):

    assert history(
        context,
        limit=limit,
    ).status_code == 422


def test_negative_offset_rejected(context):

    assert history(
        context,
        offset=-1,
    ).status_code == 422


def test_boundary_version_required(context):

    response = context["client"].get(
        context["endpoint"]
    )

    assert response.status_code == 422


def test_invalid_boundary_version(context):

    response = history(
        context,
        boundary_version=0,
    )

    assert response.status_code == 422


def test_unknown_field_rejected(context):

    response = context["client"].get(

        endpoint(
            field_id=uuid4()
        ),

        params={"boundary_version": 1},

    )

    assert response.status_code == 404


def test_unknown_farm_rejected(context):

    response = context["client"].get(

        endpoint(
            farm_id=uuid4()
        ),

        params={"boundary_version": 1},

    )

    assert response.status_code == 404


def test_unauthorized_owner_rejected(context):

    context["principal"].id = uuid4()

    assert history(
        context
    ).status_code == 404

    assert observations(
        context,
        "ALF",
    ).status_code == 404

    assert provenance(
        context,
        "ALF",
    ).status_code == 404


def test_unknown_boundary_version(context):

    response = history(
        context,
        boundary_version=999999,
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "resource",
    ["observations", "provenance"],
)
def test_unknown_acquisition_rejected(
    context,
    resource,
):

    response = context["client"].get(

        f'{context["endpoint"]}/'
        f"{uuid4()}/{resource}",

        params={"boundary_version": 1},

    )

    assert response.status_code == 404


def test_internal_metadata_protection(context):

    responses = [

        history(context),

        observations(context, "ALF"),

        provenance(context, "ALF"),

    ]

    forbidden = {

        "asset_reference",

        "asset_path",

        "geometry_sha256",

        "request_parameters",

        "processing_metadata",

        "latitude",

        "longitude",

        "owner_id",

        "error_message",

        "cells",

    }

    for response in responses:

        assert response.status_code == 200

        payload = response.json()

        records = (
            payload
            if isinstance(payload, list)
            else [payload]
        )

        for record in records:

            assert forbidden.isdisjoint(record)

        assert "C:\\GeoFarmX" not in response.text


def test_corrupted_provenance_rejected(
    context,
    monkeypatch,
):

    def invalid_manifest(*args, **kwargs):

        raise ValueError(
            "Synthetic private storage error."
        )

    monkeypatch.setattr(
        api.AgricultureAssetStore,
        "load",
        invalid_manifest,
    )

    response = provenance(
        context,
        "ALF",
    )

    assert response.status_code == 409

    assert "Synthetic private storage error" not in (
        response.text
    )


def test_incomplete_acquisition_request_rejected(context):

    response = context["client"].post(

        context["endpoint"],

        params={"boundary_version": 1},

        json={},

    )

    assert response.status_code == 422


def test_unauthenticated_request_rejected(context):

    context["app"].dependency_overrides.pop(
        api.require_farmer
    )

    response = history(context)

    assert response.status_code == 401


def test_agricultural_routes_registered():

    from app.main import app

    paths = app.openapi()["paths"]

    prefix = (
        "/api/v1/farms/{farm_id}/fields/{field_id}"
        "/location/intelligence/agriculture/acquisitions"
    )

    for suffix in (
        "",
        "/{acquisition_id}/observations",
        "/{acquisition_id}/provenance",
    ):

        assert prefix + suffix in paths

        assert "get" in paths[prefix + suffix]

        assert ("post" in paths[prefix + suffix]) == (suffix == "")
