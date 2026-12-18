"""Transactional PostGIS hydrology repository integration tests."""

import os

from uuid import uuid4

import pytest

from sqlalchemy import text

from shapely.geometry import box

from app.db.session import get_engine

from app.services.hydrology.hydrology_repository import (
    analyze_registered_field,
)


@pytest.fixture
def environment():

    if os.getenv("RUN_DATABASE_TESTS") != "1":

        pytest.skip(
            "Real database integration tests disabled."
        )

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    assert engine.url.host in (
        "localhost",
        "127.0.0.1",
        "::1",
    )

    region = "qa_" + uuid4().hex

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            assert connection.scalar(
                text("SELECT current_database()")
            ) == "geofarmx"

            assert connection.scalar(
                text("SELECT current_user")
            ) == "geofarmx_app"

            source = connection.execute(
                text("""
                    SELECT
                        id,
                        is_enabled,
                        access_status,
                        license_status,
                        license_identifier,
                        license_checked_at,
                        last_verified_at
                    FROM data_sources
                    WHERE code = 'hydrobasins_global'
                """)
            ).mappings().one()

            original_source = dict(source)

            source_id = source["id"]

            # Synthetic test permission.
            # Never committed to the database.

            connection.execute(
                text("""
                    UPDATE data_sources
                    SET
                        is_enabled = TRUE,
                        access_status = 'available',
                        license_status = 'permitted',
                        license_identifier =
                            'Synthetic QA permission',
                        license_checked_at = NOW(),
                        last_verified_at = NOW()
                    WHERE id = :source_id
                """),
                {"source_id": source_id},
            )

            dataset_ids = {}

            for level in (6, 8):

                dataset_id = uuid4()

                dataset_ids[level] = dataset_id

                connection.execute(
                    text("""
                        INSERT INTO hydrological_datasets (
                            id,
                            source_id,
                            dataset_name,
                            dataset_version,
                            region,
                            basin_level,
                            archive_filename,
                            download_url,
                            sha256,
                            archive_size_bytes,
                            expected_feature_count,
                            actual_feature_count,
                            license_name,
                            license_url,
                            license_status,
                            license_checked_at,
                            source_attribution,
                            validation_status,
                            provenance,
                            is_active
                        )
                        VALUES (
                            :id,
                            :source_id,
                            'Synthetic QA HydroBASINS',
                            'qa_v1',
                            :region,
                            :level,
                            'synthetic.zip',
                            'https://example.invalid/data',
                            :sha256,
                            100,
                            1,
                            1,
                            'Synthetic QA licence',
                            'https://example.invalid/license',
                            'permitted',
                            NOW(),
                            'Synthetic QA data',
                            'validated',
                            '{}'::jsonb,
                            FALSE
                        )
                    """),
                    {
                        "id": dataset_id,
                        "source_id": source_id,
                        "region": region,
                        "level": level,
                        "sha256": str(level) * 64,
                    },
                )

                connection.execute(
                    text("""
                        INSERT INTO hydrological_basins (
                            id,
                            dataset_id,
                            basin_id,
                            pfaf_id,
                            sub_basin_area_km2,
                            upstream_area_km2,
                            endorheic_indicator,
                            coastal_indicator,
                            source_properties,
                            geometry
                        )
                        VALUES (
                            :id,
                            :dataset_id,
                            :basin_id,
                            :pfaf_id,
                            100,
                            200,
                            0,
                            0,
                            '{}'::jsonb,
                            ST_Multi(
                                ST_MakeEnvelope(
                                    77.4,
                                    10.4,
                                    77.6,
                                    10.6,
                                    4326
                                )
                            )
                        )
                    """),
                    {
                        "id": uuid4(),
                        "dataset_id": dataset_id,
                        "basin_id": (
                            "4061148830"
                            if level == 6
                            else "4081150490"
                        ),
                        "pfaf_id": (
                            "453802"
                            if level == 6
                            else "45380280"
                        ),
                    },
                )

                connection.execute(
                    text("""
                        UPDATE hydrological_datasets
                        SET is_active = TRUE
                        WHERE id = :dataset_id
                    """),
                    {"dataset_id": dataset_id},
                )

            yield {
                "connection": connection,
                "source_id": source_id,
                "dataset_ids": dataset_ids,
                "region": region,
            }

        finally:

            if transaction.is_active:

                transaction.rollback()

    with engine.connect() as verification:

        count = verification.scalar(
            text("""
                SELECT COUNT(*)
                FROM hydrological_datasets
                WHERE region = :region
            """),
            {"region": region},
        )

        assert count == 0

        current_source = verification.execute(
            text("""
                SELECT
                    id,
                    is_enabled,
                    access_status,
                    license_status,
                    license_identifier,
                    license_checked_at,
                    last_verified_at
                FROM data_sources
                WHERE id = :source_id
            """),
            {"source_id": source_id},
        ).mappings().one()

        assert dict(current_source) == original_source


def test_governed_postgis_lookup(environment):

    connection = environment["connection"]

    region = environment["region"]

    field = box(
        77.495,
        10.495,
        77.505,
        10.505,
    )

    def lookup():

        return analyze_registered_field(
            connection,
            field,
            region=region,
        )

    # Approved compatible datasets.

    result = lookup()

    assert result["status"] == "complete"

    assert len(result["dataset_provenance"]) == 2

    assert result["hierarchy"][0]["status"] == (
        "verified"
    )

    assert all(
        level["combined_coverage_percent"]
        == pytest.approx(100.0)
        for level in result["levels"]
    )

    # Approved data outside its geographical coverage.

    outside = analyze_registered_field(
        connection,
        box(80, 12, 80.01, 12.01),
        region=region,
    )

    assert outside["status"] == "no_data"

    # Inactive required dataset must be excluded.

    level_8_id = environment["dataset_ids"][8]

    connection.execute(
        text("""
            UPDATE hydrological_datasets
            SET is_active = FALSE
            WHERE id = :dataset_id
        """),
        {"dataset_id": level_8_id},
    )

    assert lookup()["status"] == "not_configured"

    # Incompatible dataset releases must be excluded.

    connection.execute(
        text("""
            UPDATE hydrological_datasets
            SET
                is_active = TRUE,
                dataset_version = 'qa_v2'
            WHERE id = :dataset_id
        """),
        {"dataset_id": level_8_id},
    )

    assert lookup()["status"] == "not_configured"

    connection.execute(
        text("""
            UPDATE hydrological_datasets
            SET dataset_version = 'qa_v1'
            WHERE id = :dataset_id
        """),
        {"dataset_id": level_8_id},
    )

    assert lookup()["status"] == "complete"

    # A disabled source must never supply results.

    connection.execute(
        text("""
            UPDATE data_sources
            SET is_enabled = FALSE
            WHERE id = :source_id
        """),
        {"source_id": environment["source_id"]},
    )

    assert lookup()["status"] == "not_configured"
