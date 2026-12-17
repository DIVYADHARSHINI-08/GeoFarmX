
"""
GeoFarmX transactional administrative boundary importer.

Imports validated NWIC administrative boundary datasets
into PostgreSQL/PostGIS without activating them.
"""

from __future__ import annotations

import argparse
import json

from pathlib import Path
from uuid import uuid4

from sqlalchemy import (
    func,
    insert,
    select,
    text,
    update,
)

from sqlalchemy.engine import Connection

from app.db.session import get_engine

from app.models import (
    AdministrativeBoundary,
    AdministrativeBoundaryDataset,
    DataSource,
)

from app.services.administrative.dataset_loader import (
    ValidatedBundle,
    file_sha256,
    load_bundle,
    read_layer,
)


SOURCE_CODE = "nwic_india_administrative"


STATE_METADATA_URL = (
    "https://nwdp.nwic.gov.in/dataset/state-boundary"
)

DISTRICT_METADATA_URL = (
    "https://nwdp.nwic.gov.in/dataset/district-boundary"
)

STATE_DOWNLOAD_URL = (
    "https://nwdp.nwic.gov.in/dataset/"
    "dd960900-34cc-4486-a95c-83200d2f2c7b/"
    "resource/f039e721-132c-4a24-9e5e-07af03064b4d/"
    "download/state_nwic_geojson.zip"
)

DISTRICT_DOWNLOAD_URL = (
    "https://nwdp.nwic.gov.in/dataset/"
    "6c1af675-1dec-4927-882c-c1ba9d73f76b/"
    "resource/8d9aa2e9-9806-4f26-a4ac-48ba21e9b96d/"
    "download/district_nwic_geojson.zip"
)


class DatasetImportError(RuntimeError):
    """Raised when an administrative import cannot proceed."""


def require(condition, message):

    if not condition:

        raise DatasetImportError(message)


def verify_database(connection: Connection):

    database = connection.scalar(
        text("SELECT current_database()")
    )

    username = connection.scalar(
        text("SELECT current_user")
    )

    require(
        database == "geofarmx",
        f"Unexpected database: {database}",
    )

    require(
        username == "geofarmx_app",
        f"Unexpected database user: {username}",
    )


def get_registered_source(connection: Connection):

    table = DataSource.__table__

    source = connection.execute(
        select(table).where(
            table.c.code == SOURCE_CODE
        )
    ).mappings().one_or_none()

    require(
        source is not None,
        "NWIC data source is not registered.",
    )

    require(
        source["category"] == "administrative",
        "Unexpected source category.",
    )

    require(
        source["country_code"] == "IN",
        "Unexpected source country.",
    )

    require(
        source["coverage_scope"] == "country",
        "Unexpected source coverage scope.",
    )

    require(
        not source["is_enabled"],
        "Candidate import requires a disabled source.",
    )

    return source


def get_layer_urls(level: int):

    if level in (0, 1):

        return (
            STATE_METADATA_URL,
            STATE_DOWNLOAD_URL,
        )

    return (
        DISTRICT_METADATA_URL,
        DISTRICT_DOWNLOAD_URL,
    )


def verify_imported_records(
    connection: Connection,
    bundle: ValidatedBundle,
    dataset_ids: dict,
):

    table = AdministrativeBoundary.__table__

    levels_by_id = {
        dataset_id: level
        for level, dataset_id in dataset_ids.items()
    }

    rows = connection.execute(
        select(
            table.c.id,
            table.c.dataset_id,
            table.c.feature_code,
            table.c.parent_boundary_id,
            table.c.source_state_code,
            table.c.geometry_repaired,
            table.c.classification_review_required,
            table.c.is_lookup_candidate,
            table.c.feature_metadata,
        ).where(
            table.c.dataset_id.in_(
                list(dataset_ids.values())
            )
        )
    ).mappings().all()

    rows_by_id = {
        row["id"]: row
        for row in rows
    }

    expected_total = sum(
        layer.feature_count
        for layer in bundle.layers
    )

    require(
        len(rows) == expected_total,
        "Stored feature count mismatch.",
    )

    for layer in bundle.layers:

        layer_count = sum(
            row["dataset_id"] == dataset_ids[layer.level]
            for row in rows
        )

        require(
            layer_count == layer.feature_count,
            f"ADM{layer.level} stored count mismatch.",
        )

    for row in rows:

        level = levels_by_id[row["dataset_id"]]

        parent_id = row["parent_boundary_id"]

        if level == 0:

            require(
                parent_id is None,
                "ADM0 must not have a parent.",
            )

            continue

        parent = rows_by_id.get(parent_id)

        require(
            parent is not None,
            f"Missing parent: {row['feature_code']}",
        )

        require(
            levels_by_id[parent["dataset_id"]] == level - 1,
            "Invalid parent administrative level.",
        )

        require(
            parent["feature_code"]
            == row["feature_metadata"].get(
                "parent_feature_code"
            ),
            "Parent feature code mismatch.",
        )

        if level == 2:

            require(
                row["source_state_code"]
                == parent["source_state_code"],
                "District parent state code mismatch.",
            )

    repaired_count = sum(
        bool(row["geometry_repaired"])
        for row in rows
    )

    review_codes = {
        row["feature_code"]
        for row in rows
        if row["classification_review_required"]
    }

    lookup_count = sum(
        bool(row["is_lookup_candidate"])
        for row in rows
    )

    require(
        repaired_count
        == bundle.manifest["geometry_repairs"],
        "Geometry repair count mismatch.",
    )

    require(
        review_codes
        == set(
            bundle.manifest[
                "classification_review_features"
            ]
        ),
        "Classification review mismatch.",
    )

    require(
        all(
            not row["is_lookup_candidate"]
            for row in rows
            if row["classification_review_required"]
        ),
        "Restricted feature marked as lookup candidate.",
    )

    require(
        lookup_count
        == expected_total - len(review_codes),
        "Lookup candidate count mismatch.",
    )

    invalid_count = connection.scalar(
        select(func.count())
        .select_from(table)
        .where(
            table.c.dataset_id.in_(
                list(dataset_ids.values())
            )
        )
        .where(
            text(
                """
                NOT ST_IsValid(geometry)
                OR ST_IsEmpty(geometry)
                OR ST_SRID(geometry) <> 4326
                OR ST_Area(geometry) <= 0
                """
            )
        )
    )

    require(
        invalid_count == 0,
        "Invalid stored geometry detected.",
    )

    return {
        "datasets": len(dataset_ids),
        "features": len(rows),
        "geometry_repairs": repaired_count,
        "classification_reviews": len(review_codes),
        "lookup_candidates": lookup_count,
        "invalid_geometries": invalid_count,
    }


BOUNDARY_INSERT_SQL = text(
    """
    INSERT INTO administrative_boundaries (
        id,
        dataset_id,
        feature_code,
        name,
        parent_boundary_id,
        source_object_id,
        source_state_code,
        source_district_code,
        source_properties,
        feature_metadata,
        geometry_repaired,
        quality_status,
        classification_review_required,
        is_lookup_candidate,
        geometry
    )
    VALUES (
        :id,
        :dataset_id,
        :feature_code,
        :name,
        :parent_boundary_id,
        :source_object_id,
        :source_state_code,
        :source_district_code,
        CAST(:source_properties AS jsonb),
        CAST(:feature_metadata AS jsonb),
        :geometry_repaired,
        :quality_status,
        :classification_review_required,
        :is_lookup_candidate,
        ST_SetSRID(
            ST_GeomFromGeoJSON(
                CAST(:geometry AS text)
            ),
            4326
        )
    )
    """
)


def import_bundle(
    connection: Connection,
    bundle: ValidatedBundle,
):
    """
    Import all three layers within the caller's transaction.

    This function never commits or activates datasets.
    """

    require(
        connection.in_transaction(),
        "An active database transaction is required.",
    )

    verify_database(connection)

    source = get_registered_source(connection)

    dataset_table = (
        AdministrativeBoundaryDataset.__table__
    )

    boundary_table = AdministrativeBoundary.__table__

    manifest = bundle.manifest

    dataset_ids = {}

    existing_datasets = {}

    layers = sorted(
        bundle.layers,
        key=lambda layer: layer.level,
    )

    # Detect previously imported versions.

    for layer in layers:

        existing = connection.execute(
            select(dataset_table).where(
                dataset_table.c.country_code == "IN",
                dataset_table.c.admin_level == layer.level,
                dataset_table.c.sha256 == layer.sha256,
            )
        ).mappings().one_or_none()

        if existing is not None:

            existing_datasets[layer.level] = existing

    if existing_datasets:

        require(
            len(existing_datasets) == len(layers),
            "Partial bundle already exists. Manual review required.",
        )

        for layer in layers:

            existing = existing_datasets[layer.level]

            require(
                existing["source_id"] == source["id"],
                "Existing dataset source mismatch.",
            )

            require(
                existing["bundle_version"]
                == manifest["bundle_version"],
                "Existing bundle version mismatch.",
            )

            require(
                existing["expected_feature_count"]
                == layer.feature_count
                and existing["actual_feature_count"]
                == layer.feature_count,
                "Existing dataset count mismatch.",
            )

            require(
                not existing["is_active"],
                "Existing dataset is already active.",
            )

            dataset_ids[layer.level] = existing["id"]

        summary = verify_imported_records(
            connection,
            bundle,
            dataset_ids,
        )

        summary["status"] = "already_imported"

        return summary

    # Import parents before children.

    imported_features = {}

    for layer in layers:

        level = layer.level

        print(f"\nImporting ADM{level}...")

        dataset_id = uuid4()

        metadata_url, download_url = get_layer_urls(
            level
        )

        provenance = {
            "provider": manifest["provider"],
            "bundle_version": manifest["bundle_version"],
            "manifest_sha256": file_sha256(
                bundle.root / "manifest.json"
            ).lower(),
            "repair_report_sha256": file_sha256(
                bundle.root / "geometry_repairs.json"
            ).lower(),
            "manifest": manifest,
            "source_filename": layer.filename,
            "derived_country_coverage": level == 0,
            "is_official_national_boundary": False,
            "production_activation_approved": False,
            "provider_boundary_id_is_internal": True,
        }

        connection.execute(
            insert(dataset_table).values(
                id=dataset_id,
                source_id=source["id"],
                country_code="IN",
                admin_level=level,
                provider_boundary_id=(
                    f"{manifest['bundle_version']}:ADM{level}"
                ),
                dataset_name=(
                    f"NWIC India ADM{level} "
                    "validated candidate"
                ),
                reference_year=manifest.get(
                    "reference_year"
                ),
                bundle_version=manifest["bundle_version"],
                license_name=manifest["license_metadata"],
                license_status="unknown",
                license_checked_at=None,
                source_attribution=(
                    "National Water Informatics Centre "
                    "(NWIC) / Survey of India"
                ),
                metadata_url=metadata_url,
                download_url=download_url,
                sha256=layer.sha256,
                expected_feature_count=layer.feature_count,
                actual_feature_count=0,
                validation_status="pending",
                provenance=provenance,
                quality_notes=(
                    "Inactive candidate dataset. "
                    "Spatial hierarchy validation and "
                    "public-use licensing remain pending. "
                    "ADM0 is derived administrative "
                    "coverage, not an authoritative "
                    "international boundary."
                ),
                is_active=False,
            )
        )

        dataset_ids[level] = dataset_id

        layer_data = read_layer(
            bundle,
            level,
        )

        # Accept a FeatureCollection or feature list.

        features = (
            layer_data["features"]
            if isinstance(layer_data, dict)
            else layer_data
        )

        require(
            len(features) == layer.feature_count,
            f"ADM{level} feature count changed.",
        )

        for index, feature in enumerate(features, 1):

            props = feature["properties"]

            feature_code = props["feature_code"]

            require(
                feature_code not in imported_features,
                f"Duplicate feature: {feature_code}",
            )

            boundary_id = uuid4()

            parent_code = props.get(
                "parent_feature_code"
            )

            parent_id = None

            if level > 0:

                parent = imported_features.get(
                    parent_code
                )

                require(
                    parent is not None,
                    f"Parent not imported: {parent_code}",
                )

                require(
                    parent["level"] == level - 1,
                    "Invalid parent hierarchy.",
                )

                if level == 2:

                    require(
                        props["source_state_code"]
                        == parent["state_code"],
                        "District parent state mismatch.",
                    )

                parent_id = parent["id"]

            else:

                require(
                    parent_code is None,
                    "ADM0 must not have a parent.",
                )

            classification_review = props.get(
                "classification_review_required",
                False,
            )

            lookup_candidate = (
                props.get("feature_role")
                == "derived_administrative_coverage"
                if level == 0
                else props.get("lookup_candidate", False)
            )

            require(
                not (
                    classification_review
                    and lookup_candidate
                ),
                "Restricted feature cannot be searchable.",
            )

            feature_metadata = {
                key: value
                for key, value in props.items()
                if key != "source_properties"
            }

            connection.execute(
                BOUNDARY_INSERT_SQL,
                {
                    "id": boundary_id,
                    "dataset_id": dataset_id,
                    "feature_code": feature_code,
                    "name": props["name"],
                    "parent_boundary_id": parent_id,
                    "source_object_id": props.get(
                        "source_objectid"
                    ),
                    "source_state_code": props.get(
                        "source_state_code"
                    ),
                    "source_district_code": props.get(
                        "source_district_code"
                    ),
                    "source_properties": json.dumps(
                        props.get("source_properties", {}),
                        allow_nan=False,
                    ),
                    "feature_metadata": json.dumps(
                        feature_metadata,
                        allow_nan=False,
                    ),
                    "geometry_repaired": props.get(
                        "geometry_repaired",
                        False,
                    ),
                    "quality_status": props["quality_status"],
                    "classification_review_required": (
                        classification_review
                    ),
                    "is_lookup_candidate": lookup_candidate,
                    "geometry": json.dumps(
                        feature["geometry"],
                        separators=(",", ":"),
                        allow_nan=False,
                    ),
                },
            )

            imported_features[feature_code] = {
                "id": boundary_id,
                "level": level,
                "state_code": props.get(
                    "source_state_code"
                ),
            }

            if index % 100 == 0:

                print(
                    f"ADM{level}: "
                    f"{index}/{len(features)} imported"
                )

        stored_count = connection.scalar(
            select(func.count())
            .select_from(boundary_table)
            .where(
                boundary_table.c.dataset_id == dataset_id
            )
        )

        require(
            stored_count == layer.feature_count,
            f"ADM{level} stored count mismatch.",
        )

        connection.execute(
            update(dataset_table)
            .where(
                dataset_table.c.id == dataset_id
            )
            .values(
                actual_feature_count=stored_count
            )
        )

        print(
            f"ADM{level}: "
            f"{stored_count} features imported."
        )

    summary = verify_imported_records(
        connection,
        bundle,
        dataset_ids,
    )

    summary["status"] = "imported"

    return summary


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Import validated administrative boundaries."
        )
    )

    parser.add_argument(
        "--bundle",
        required=True,
        type=Path,
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument(
        "--rollback-test",
        action="store_true",
        help="Test database insertion without persisting.",
    )

    mode.add_argument(
        "--apply",
        action="store_true",
        help="Persist inactive candidate datasets.",
    )

    args = parser.parse_args()

    bundle = load_bundle(args.bundle)

    engine = get_engine()

    require(
        engine.dialect.name == "postgresql",
        "PostgreSQL is required.",
    )

    require(
        engine.url.host in (
            "localhost",
            "127.0.0.1",
            "::1",
        ),
        "Only a local database is permitted.",
    )

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            result = import_bundle(
                connection,
                bundle,
            )

            print("\n===== IMPORT SUMMARY =====")

            for key, value in result.items():

                print(f"{key}: {value}")

            if args.rollback_test:

                require(
                    result["status"] == "imported",
                    "Rollback test requires a new bundle.",
                )

                print("\nTesting duplicate prevention...")

                repeat = import_bundle(
                    connection,
                    bundle,
                )

                require(
                    repeat["status"] == "already_imported",
                    "Duplicate prevention failed.",
                )

                print(
                    "Duplicate prevention: PASSED"
                )

                transaction.rollback()

                print("\nTransaction rolled back.")
                print("No import records persisted.")

            else:

                transaction.commit()

                print("\nTransaction committed.")
                print("Datasets remain inactive.")

        except BaseException:

            if transaction.is_active:

                transaction.rollback()

            raise

    print("\nProduction activation: NOT APPROVED")

    print("Administrative import operation completed.")


if __name__ == "__main__":

    main()
