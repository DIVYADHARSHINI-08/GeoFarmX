
"""
GeoFarmX administrative importer integration tests.

Synthetic database operations are rolled back.
The real NWIC dataset is checked without modification.
"""

import hashlib
import json
import os

from unittest.mock import Mock
from uuid import uuid4

import pytest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.session import get_engine

from app.services.administrative import (
    dataset_importer,
)

from app.services.administrative.dataset_loader import (
    LayerSpec,
    ValidatedBundle,
)

from app.services.administrative.dataset_importer import (
    DatasetImportError,
    import_bundle,
)

from app.services.administrative.spatial_validator import (
    SpatialValidationError,
)

from app.services.administrative.validation_approval import (
    approve_spatial_validation,
)


@pytest.fixture
def db_connection():

    if os.getenv("RUN_DATABASE_TESTS") != "1":

        pytest.skip(
            "Database integration tests disabled."
        )

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    assert engine.url.host in (
        "localhost",
        "127.0.0.1",
        "::1",
    )

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            assert connection.scalar(
                text("SELECT current_database()")
            ) == "geofarmx"

            assert connection.scalar(
                text("SELECT current_user")
            ) == "geofarmx_app"

            yield connection

        finally:

            if transaction.is_active:

                transaction.rollback()


def rectangle(west, south, east, north):

    return {
        "type": "MultiPolygon",

        "coordinates": [
            [
                [
                    [west, south],
                    [east, south],
                    [east, north],
                    [west, north],
                    [west, south],
                ]
            ]
        ],
    }


def make_feature(
    level,
    code,
    name,
    geometry,
    parent=None,
    state_code=None,
    district_code=None,
    restricted=False,
):

    properties = {

        "feature_code": code,

        "name": name,

        "country_code": "IN",

        "admin_level": level,

        "parent_feature_code": parent,

        "quality_status": (
            "classification_review"
            if restricted
            else "validated_candidate"
        ),
    }

    if level == 0:

        properties.update({

            "feature_role": (
                "derived_administrative_coverage"
            ),

            "is_official_national_boundary": False,
        })

    else:

        properties.update({

            "source_objectid": code.split(":")[-1],

            "source_state_code": state_code,

            "source_district_code": district_code,

            "geometry_repaired": False,

            "classification_review_required": (
                restricted
            ),

            "lookup_candidate": not restricted,

            "source_properties": {
                "synthetic_test": True,
            },
        })

    return {

        "type": "Feature",

        "properties": properties,

        "geometry": geometry,
    }


@pytest.fixture
def synthetic_bundle(
    tmp_path,
    monkeypatch,
    db_connection,
):

    # Reproduce the original candidate-import state
    # exclusively inside the rollback transaction.

    db_connection.execute(
        text("""
            UPDATE administrative_boundary_datasets

            SET is_active = FALSE

            WHERE country_code = 'IN'
              AND is_active
        """)
    )

    result = db_connection.execute(
        text("""
            UPDATE data_sources

            SET is_enabled = FALSE,
                access_status = 'unknown',
                license_status = 'unknown',
                license_checked_at = NULL

            WHERE code = 'nwic_india_administrative'
        """)
    )

    assert result.rowcount == 1

    version = f"qa_{uuid4().hex}"

    country_code = "nwic:derived:IN"

    state_code = "nwic:adm1:9001"

    district_code = "nwic:adm2:9002"

    restricted_code = "nwic:adm2:9003"

    features = {

        0: [
            make_feature(
                level=0,
                code=country_code,
                name="Synthetic country coverage",
                geometry=rectangle(
                    78, 8, 80, 10
                ),
            )
        ],

        1: [
            make_feature(
                level=1,
                code=state_code,
                name="Synthetic state",
                parent=country_code,
                state_code="99",
                geometry=rectangle(
                    78, 8, 80, 10
                ),
            )
        ],

        2: [

            make_feature(
                level=2,
                code=district_code,
                name="Synthetic district",
                parent=state_code,
                state_code="99",
                district_code="101",
                geometry=rectangle(
                    78, 8, 79, 10
                ),
            ),

            make_feature(
                level=2,
                code=restricted_code,
                name="Synthetic restricted district",
                parent=state_code,
                state_code="99",
                district_code="999",
                restricted=True,
                geometry=rectangle(
                    79, 8, 80, 10
                ),
            ),
        ],
    }

    layers = []

    for level in (0, 1, 2):

        filename = f"ADM{level}.geojson"

        payload = {

            "type": "FeatureCollection",

            "test_version": version,

            "features": features[level],
        }

        content = json.dumps(
            payload
        ).encode("utf-8")

        path = tmp_path / filename

        path.write_bytes(content)

        layers.append(
            LayerSpec(
                level=level,
                filename=filename,
                feature_count=len(features[level]),
                sha256=hashlib.sha256(
                    content
                ).hexdigest(),
            )
        )

    manifest = {

        "bundle_version": version,

        "provider": "Synthetic integration test",

        "country_code": "IN",

        "output_crs": 4326,

        "reference_year": None,

        "license_metadata": "Synthetic test only",

        "license_status": "unknown",

        "production_activation_approved": False,

        "geometry_repairs": 0,

        "total_features": 4,

        "classification_review_features": [
            restricted_code
        ],
    }

    (tmp_path / "manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    (tmp_path / "geometry_repairs.json").write_text(
        "[]",
        encoding="utf-8",
    )

    bundle = ValidatedBundle(
        root=tmp_path,
        manifest=manifest,
        layers=tuple(layers),
    )

    # Isolate persistence tests from the NWIC-specific
    # loader. Loader validation has its own test suite.

    monkeypatch.setattr(
        dataset_importer,
        "read_layer",
        lambda validated_bundle, level: features[level],
    )

    return bundle, features


def count_datasets(connection, version):

    return connection.scalar(
        text("""
            SELECT COUNT(*)

            FROM administrative_boundary_datasets

            WHERE bundle_version = :version
        """),
        {"version": version},
    )


def test_import_requires_transaction():

    connection = Mock()

    connection.in_transaction.return_value = False

    with pytest.raises(
        DatasetImportError,
        match="active database transaction",
    ):

        import_bundle(
            connection,
            Mock(),
        )


def test_approval_requires_transaction():

    connection = Mock()

    connection.in_transaction.return_value = False

    with pytest.raises(
        SpatialValidationError,
        match="active database transaction",
    ):

        approve_spatial_validation(
            connection
        )


def test_successful_boundary_import(
    db_connection,
    synthetic_bundle,
):

    bundle, _ = synthetic_bundle

    result = import_bundle(
        db_connection,
        bundle,
    )

    assert result["status"] == "imported"

    assert result["datasets"] == 3

    assert result["features"] == 4

    assert result["geometry_repairs"] == 0

    assert result["classification_reviews"] == 1

    assert result["lookup_candidates"] == 3

    assert result["invalid_geometries"] == 0

    rows = db_connection.execute(
        text("""
            SELECT
                b.feature_code,
                d.admin_level,
                b.parent_boundary_id,
                parent.feature_code AS parent_code,
                b.classification_review_required,
                b.is_lookup_candidate

            FROM administrative_boundaries AS b

            JOIN administrative_boundary_datasets AS d
                ON b.dataset_id = d.id

            LEFT JOIN administrative_boundaries AS parent
                ON b.parent_boundary_id = parent.id

            WHERE d.bundle_version = :version

            ORDER BY
                d.admin_level,
                b.feature_code
        """),
        {
            "version": bundle.manifest[
                "bundle_version"
            ]
        },
    ).mappings().all()

    assert len(rows) == 4

    assert rows[0]["parent_boundary_id"] is None

    assert rows[1]["parent_code"] == (
        "nwic:derived:IN"
    )

    assert rows[2]["parent_code"] == (
        "nwic:adm1:9001"
    )

    assert rows[3]["parent_code"] == (
        "nwic:adm1:9001"
    )

    assert rows[3][
        "classification_review_required"
    ] is True

    assert rows[3][
        "is_lookup_candidate"
    ] is False


def test_duplicate_import_prevention(
    db_connection,
    synthetic_bundle,
):

    bundle, _ = synthetic_bundle

    first = import_bundle(
        db_connection,
        bundle,
    )

    second = import_bundle(
        db_connection,
        bundle,
    )

    assert first["status"] == "imported"

    assert second["status"] == (
        "already_imported"
    )

    assert second["features"] == 4

    assert count_datasets(
        db_connection,
        bundle.manifest["bundle_version"],
    ) == 3


def test_invalid_geometry_rolls_back_import(
    db_connection,
    synthetic_bundle,
):

    bundle, features = synthetic_bundle

    # Self-intersecting polygon (bow-tie).

    features[2][1]["geometry"] = {

        "type": "MultiPolygon",

        "coordinates": [
            [
                [
                    [79, 8],
                    [80, 10],
                    [79, 10],
                    [80, 8],
                    [79, 8],
                ]
            ]
        ],
    }

    with pytest.raises(IntegrityError):

        with db_connection.begin_nested():

            import_bundle(
                db_connection,
                bundle,
            )

    # Country and state inserts must also disappear.

    assert count_datasets(
        db_connection,
        bundle.manifest["bundle_version"],
    ) == 0


def test_unlicensed_dataset_cannot_activate(
    db_connection,
    synthetic_bundle,
):

    bundle, _ = synthetic_bundle

    import_bundle(
        db_connection,
        bundle,
    )

    candidate = db_connection.execute(
        text("""
            UPDATE administrative_boundary_datasets

            SET validation_status = 'validated'

            WHERE bundle_version = :version
              AND admin_level = 0

            RETURNING
                license_status,
                license_checked_at,
                actual_feature_count,
                expected_feature_count
        """),
        {
            "version": bundle.manifest["bundle_version"]
        },
    ).mappings().one()

    assert candidate["license_status"] == "unknown"
    assert candidate["license_checked_at"] is None

    assert (
        candidate["actual_feature_count"]
        == candidate["expected_feature_count"]
    )

    with pytest.raises(IntegrityError) as error:

        with db_connection.begin_nested():

            db_connection.execute(
                text("""
                    UPDATE
                        administrative_boundary_datasets

                    SET is_active = TRUE

                    WHERE bundle_version = :version
                      AND admin_level = 0
                """),
                {
                    "version": bundle.manifest[
                        "bundle_version"
                    ]
                },
            )

    constraint = error.value.orig.diag.constraint_name

    assert constraint is not None
    assert constraint.endswith("active_approved")

    active_count = db_connection.scalar(
        text("""
            SELECT COUNT(*)

            FROM administrative_boundary_datasets

            WHERE bundle_version = :version
              AND is_active
        """),
        {
            "version": bundle.manifest[
                "bundle_version"
            ]
        },
    )

    assert active_count == 0


def test_real_nwic_validation_governance(
    db_connection,
):

    rows = db_connection.execute(
        text("""
            SELECT
                d.admin_level,
                d.actual_feature_count,
                d.validation_status,
                d.license_status,
                d.is_active,
                d.provenance,
                s.is_enabled

            FROM administrative_boundary_datasets AS d

            JOIN data_sources AS s
                ON d.source_id = s.id

            WHERE d.country_code = 'IN'

              AND d.bundle_version = (
                  'nwic_validation_v1'
              )

              AND s.code = (
                  'nwic_india_administrative'
              )

            ORDER BY d.admin_level
        """)
    ).mappings().all()

    assert len(rows) == 3

    assert [
        row["actual_feature_count"]
        for row in rows
    ] == [1, 36, 733]

    activation_states = {
        row["is_active"]
        for row in rows
    }

    assert len(activation_states) == 1

    for row in rows:

        assert row["validation_status"] == "validated"

        if row["is_active"]:

            assert row["license_status"] == "permitted"

            assert row["is_enabled"] is True

            assert row["provenance"]["is_synthetic"] is False

            assert row["provenance"].get("local_use_review")

        else:

            assert row["license_status"] == "unknown"

            assert row["is_enabled"] is False

        assert (
            row["provenance"]["production_activation_approved"]
            is False
        )

        assert (
            row["provenance"]["manifest"]["license_status"]
            == "unknown"
        )

        evidence = row["provenance"][
            "spatial_validation"
        ]

        assert evidence[
            "relationships_assessed"
        ] == 769

        assert evidence[
            "relationship_failures"
        ] == 0

        assert evidence[
            "parent_groups_assessed"
        ] == 37

        assert evidence[
            "coverage_failures"
        ] == 0

        assert evidence[
            "spatial_validation_passed"
        ] is True

        assert evidence[
            "production_activation_approved"
        ] is False

    counts = db_connection.execute(
        text("""
            SELECT
                b.quality_status,
                COUNT(*) AS feature_count

            FROM administrative_boundaries AS b

            JOIN administrative_boundary_datasets AS d
                ON b.dataset_id = d.id

            WHERE d.country_code = 'IN'

              AND d.bundle_version = (
                  'nwic_validation_v1'
              )

            GROUP BY b.quality_status
        """)
    ).mappings().all()

    assert {
        row["quality_status"]: row["feature_count"]
        for row in counts
    } == {
        "validated": 768,
        "classification_review": 2,
    }
