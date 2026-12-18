"""Governed, transactional HydroBASINS PostGIS importer."""

import argparse
import json
import os
import tempfile

from pathlib import Path

import shapefile

from geoalchemy2.shape import from_shape

from pyproj import CRS

from shapely.geometry import (
    MultiPolygon,
    Polygon,
    shape,
)

from sqlalchemy import (
    func,
    insert,
    select,
    text,
)

from sqlalchemy.orm import Session

from app.models import (
    DataSource,
    HydrologicalDataset,
    HydrologicalBasin,
)

from app.services.hydrology.hydrology_processing import (
    BasinFeature,
    validate_basin,
)

from app.services.hydrology.hydrobasins_adapter import (
    BASE_URL,
    REQUIRED_FIELDS,
    archive_filename,
    extract_components,
    optional_float,
    optional_identifier,
    optional_integer,
    sha256_file,
)


from app.services.hydrology.hydrobasins_geometry_repair import (
    load_repair_plan,
    repair_if_approved,
)


IMPORT_VERSION = "hydrobasins_import_v2"

DATASET_VERSION = "v1c"

REGION = "asia"

LEVELS = (6, 8)

BATCH_SIZE = 250

EXPECTED_COUNTS = {
    6: 2489,
    8: 28907,
}

EXPECTED_CHECKSUMS = {
    6: (
        "7131e675b93e4e0d1185fa597c966026c8"
        "fc25cb4616ab0622505fa3caf2ce2c"
    ),
    8: (
        "878c56bb4253a7c86273dbf5babb0b7093"
        "d344f8448d71163b88605860074c16"
    ),
}

LICENSE_NAME = (
    "HydroSHEDS Version 1 License Agreement"
)

LICENSE_URL = (
    "https://data.hydrosheds.org/file/"
    "technical-documentation/"
    "HydroSHEDS_TechDoc_v1_4.pdf"
)


def default_cache_directory():

    return (
        Path(os.environ["LOCALAPPDATA"])
        / "GeoFarmX"
        / "hydrobasins_validation"
    )


def verify_archive(archive, level):

    if not archive.is_file():

        raise RuntimeError(
            f"Archive unavailable: {archive.name}"
        )

    if archive.stat().st_size > 150 * 1024 * 1024:

        raise RuntimeError(
            "Archive exceeds permitted size."
        )

    checksum = sha256_file(archive)

    if checksum != EXPECTED_CHECKSUMS[level]:

        raise RuntimeError(
            f"Recorded checksum mismatch at level {level}."
        )

    return checksum


def iter_archive_features(directory, level, repair_plan=None):

    archive = (
        Path(directory)
        / archive_filename(level)
    )

    verify_archive(
        archive,
        level,
    )

    seen = set()

    with tempfile.TemporaryDirectory() as temporary:

        stem = extract_components(
            archive,
            level,
            temporary,
        )

        projection = CRS.from_wkt(
            stem.with_suffix(".prj").read_text(
                encoding="utf-8-sig"
            )
        )

        if not projection.equals(
            CRS.from_epsg(4326),
            ignore_axis_order=True,
        ):

            raise RuntimeError(
                "Unexpected HydroBASINS CRS."
            )

        with shapefile.Reader(
            str(stem.with_suffix(".shp"))
        ) as reader:

            if reader.shapeType != shapefile.POLYGON:

                raise RuntimeError(
                    "Unexpected source geometry type."
                )

            if len(reader) != EXPECTED_COUNTS[level]:

                raise RuntimeError(
                    "Unexpected source feature count."
                )

            columns = [
                item[0].upper()
                for item in reader.fields[1:]
            ]

            if not REQUIRED_FIELDS <= set(columns):

                raise RuntimeError(
                    "Missing required source attributes."
                )

            for item in reader.iterShapeRecords():

                values = dict(
                    zip(columns, item.record)
                )

                basin_id = str(
                    values.get("HYBAS_ID")
                )

                try:

                    if basin_id in seen:

                        raise ValueError(
                            "Duplicate basin identifier."
                        )

                    seen.add(basin_id)

                    geometry = shape(
                        item.shape.__geo_interface__
                    )

                    geometry, repair_metadata = repair_if_approved(
                        geometry,
                        level,
                        basin_id,
                        repair_plan,
                    )

                    if repair_metadata is not None:

                        if "_geofarmx_geometry_repair" in values:

                            raise ValueError(
                                "Reserved repair metadata key already exists."
                            )

                        values["_geofarmx_geometry_repair"] = (
                            repair_metadata
                        )

                    feature = BasinFeature(
                        level=level,
                        basin_id=optional_identifier(
                            values["HYBAS_ID"]
                        ),
                        pfaf_id=optional_identifier(
                            values["PFAF_ID"]
                        ),
                        geometry=geometry,
                        next_downstream_id=optional_identifier(
                            values["NEXT_DOWN"]
                        ),
                        main_basin_id=optional_identifier(
                            values["MAIN_BAS"]
                        ),
                        sub_basin_area_km2=optional_float(
                            values["SUB_AREA"]
                        ),
                        upstream_area_km2=optional_float(
                            values["UP_AREA"]
                        ),
                        endorheic_indicator=optional_integer(
                            values["ENDO"]
                        ),
                        coastal_indicator=optional_integer(
                            values["COAST"]
                        ),
                    )

                    validate_basin(feature)

                    json.dumps(
                        values,
                        allow_nan=False,
                    )

                except (
                    ValueError,
                    TypeError,
                    OverflowError,
                ) as error:

                    yield {
                        "feature": None,
                        "source_properties": values,
                        "error": str(error),
                        "basin_id": basin_id,
                    }

                    continue

                yield {
                    "feature": feature,
                    "source_properties": values,
                    "error": None,
                    "basin_id": basin_id,
                }


def audit_dataset(directory, level, repair_plan=None):

    report = {
        "level": level,
        "expected_feature_count": EXPECTED_COUNTS[level],
        "inspected_feature_count": 0,
        "valid_feature_count": 0,
        "repaired_feature_count": 0,
        "repair_report_sha256": (
            repair_plan.report_sha256
            if repair_plan is not None
            else None
        ),
        "invalid_feature_count": 0,
        "error_categories": {},
        "error_examples": [],
    }

    print(
        f"\nAuditing Level {level} source features..."
    )

    for item in iter_archive_features(
        directory,
        level,
        repair_plan,
    ):

        report["inspected_feature_count"] += 1

        if item["error"] is None:

            report["valid_feature_count"] += 1

            if "_geofarmx_geometry_repair" in (
                item["source_properties"]
            ):

                report["repaired_feature_count"] += 1

        else:

            report["invalid_feature_count"] += 1

            reason = item["error"]

            categories = report[
                "error_categories"
            ]

            categories[reason] = (
                categories.get(reason, 0) + 1
            )

            if len(report["error_examples"]) < 15:

                report["error_examples"].append({
                    "basin_id": item["basin_id"],
                    "reason": reason,
                })

        if (
            report["inspected_feature_count"]
            % 5000 == 0
        ):

            print(
                "Inspected:",
                report["inspected_feature_count"],
            )

    return report


def audit_all_datasets(directory, repair_plan=None):

    reports = [
        audit_dataset(directory, level, repair_plan)
        for level in LEVELS
    ]

    print("\n===== COMPLETE DATASET AUDIT =====")

    print(
        json.dumps(
            reports,
            indent=4,
            allow_nan=False,
        )
    )

    passed = all(
        report["invalid_feature_count"] == 0
        and report["repaired_feature_count"] == (
            repair_plan.count_for_level(report["level"])
            if repair_plan is not None
            else 0
        )
        and report["inspected_feature_count"]
        == report["expected_feature_count"]
        and report["valid_feature_count"]
        == report["expected_feature_count"]
        for report in reports
    )

    print("\nTotal inspected:", sum(
        report["inspected_feature_count"]
        for report in reports
    ))

    print("Total valid:", sum(
        report["valid_feature_count"]
        for report in reports
    ))

    print("Total invalid:", sum(
        report["invalid_feature_count"]
        for report in reports
    ))

    print(
        "Full dataset audit:",
        "PASSED" if passed else "FAILED",
    )

    return reports, passed


def create_dataset(
    session,
    source_id,
    directory,
    level,
    audit_report,
):

    archive = (
        Path(directory)
        / archive_filename(level)
    )

    checksum = verify_archive(
        archive,
        level,
    )

    existing = session.scalar(
        select(HydrologicalDataset.id)
        .where(
            HydrologicalDataset.source_id == source_id,
            HydrologicalDataset.region == REGION,
            HydrologicalDataset.basin_level == level,
            HydrologicalDataset.dataset_version
            == DATASET_VERSION,
            HydrologicalDataset.sha256 == checksum,
        )
    )

    if existing is not None:

        raise RuntimeError(
            f"Level {level} dataset already imported."
        )

    dataset = HydrologicalDataset(
        source_id=source_id,
        dataset_name="HydroBASINS",
        dataset_version=DATASET_VERSION,
        region=REGION,
        basin_level=level,
        archive_filename=archive.name,
        download_url=BASE_URL + archive.name,
        sha256=checksum,
        archive_size_bytes=archive.stat().st_size,
        expected_feature_count=EXPECTED_COUNTS[level],
        actual_feature_count=0,
        license_name=LICENSE_NAME,
        license_url=LICENSE_URL,
        license_status="unknown",
        source_attribution=(
            "HydroBASINS, HydroSHEDS; "
            "Lehner and Grill (2013)"
        ),
        validation_status="pending",
        is_active=False,
        provenance={
            "import_version": IMPORT_VERSION,
            "archive_checksum_baseline_matched": True,
            "source_crs": "EPSG:4326",
            "region": REGION,
            "basin_level": level,
            "archive_audit": audit_report,
            "geometry_repair_performed": (
                audit_report["repaired_feature_count"] > 0
            ),
            "repaired_feature_count": (
                audit_report["repaired_feature_count"]
            ),
            "repair_report_sha256": (
                audit_report["repair_report_sha256"]
            ),
            "geometry_simplification_performed": False,
        },
    )

    session.add(dataset)

    session.flush()

    return dataset


def insert_features(
    session,
    dataset,
    directory,
    repair_plan=None,
):

    batch = []

    imported = 0

    for item in iter_archive_features(
        directory,
        dataset.basin_level,
        repair_plan,
    ):

        if item["error"] is not None:

            raise RuntimeError(
                f"Source validation failed for "
                f"{item['basin_id']}: {item['error']}"
            )

        feature = item["feature"]

        geometry = feature.geometry

        if isinstance(geometry, Polygon):

            geometry = MultiPolygon(
                [geometry]
            )

        batch.append({
            "dataset_id": dataset.id,
            "basin_id": feature.basin_id,
            "pfaf_id": feature.pfaf_id,
            "next_downstream_id": (
                feature.next_downstream_id
            ),
            "main_basin_id": (
                feature.main_basin_id
            ),
            "sub_basin_area_km2": (
                feature.sub_basin_area_km2
            ),
            "upstream_area_km2": (
                feature.upstream_area_km2
            ),
            "endorheic_indicator": (
                feature.endorheic_indicator
            ),
            "coastal_indicator": (
                feature.coastal_indicator
            ),
            "source_properties": (
                item["source_properties"]
            ),
            "geometry": from_shape(
                geometry,
                srid=4326,
            ),
        })

        if len(batch) >= BATCH_SIZE:

            session.execute(
                insert(HydrologicalBasin),
                batch,
            )

            imported += len(batch)

            batch.clear()

            if imported % 1000 == 0:

                print(
                    f"Level {dataset.basin_level}: "
                    f"{imported} features inserted "
                    "within transaction."
                )

    if batch:

        session.execute(
            insert(HydrologicalBasin),
            batch,
        )

        imported += len(batch)

    session.flush()

    database_count = session.scalar(
        select(func.count())
        .select_from(HydrologicalBasin)
        .where(
            HydrologicalBasin.dataset_id
            == dataset.id
        )
    )

    if (
        imported != dataset.expected_feature_count
        or database_count != imported
    ):

        raise RuntimeError(
            "Imported feature count mismatch."
        )

    dataset.actual_feature_count = imported

    dataset.validation_status = "validated"

    dataset.is_active = False

    session.flush()

    return imported


def import_datasets(directory, reports, repair_plan=None):

    from app.db.session import get_engine

    engine = get_engine()

    if engine.dialect.name != "postgresql":

        raise RuntimeError(
            "PostgreSQL is required."
        )

    if engine.url.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:

        raise RuntimeError(
            "Import restricted to local development."
        )

    total_imported = 0

    with Session(engine) as session:

        with session.begin():

            database_name = session.scalar(
                text("SELECT current_database()")
            )

            database_user = session.scalar(
                text("SELECT current_user")
            )

            if database_name != "geofarmx":

                raise RuntimeError(
                    "Unexpected database name."
                )

            if database_user != "geofarmx_app":

                raise RuntimeError(
                    "Unexpected database user."
                )

            source = session.scalar(
                select(DataSource)
                .where(
                    DataSource.code
                    == "hydrobasins_global"
                )
                .with_for_update()
            )

            if source is None:

                raise RuntimeError(
                    "HydroBASINS source not registered."
                )

            if source.is_enabled:

                raise RuntimeError(
                    "Expected an inactive source "
                    "during initial ingestion."
                )

            for report in reports:

                level = report["level"]

                dataset = create_dataset(
                    session,
                    source.id,
                    directory,
                    level,
                    report,
                )

                imported = insert_features(
                    session,
                    dataset,
                    directory,
                    repair_plan,
                )

                total_imported += imported

            if total_imported != sum(
                EXPECTED_COUNTS.values()
            ):

                raise RuntimeError(
                    "Combined import count mismatch."
                )

    print("\n===== IMPORT TRANSACTION =====")

    print("PostgreSQL transaction: COMMITTED")

    print("Imported datasets:", len(reports))

    print("Imported basin features:", total_imported)

    print("Source activation performed: NONE")

    print("Datasets remain inactive.")

    print("\nHYDROBASINS DATABASE IMPORT: PASSED")


def main():

    parser = argparse.ArgumentParser(
        description=(
            "GeoFarmX governed HydroBASINS importer"
        )
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    parser.add_argument(
        "--cache-directory",
        type=Path,
        default=default_cache_directory(),
    )

    parser.add_argument(
        "--repair-report",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    repair_plan = (
        load_repair_plan(
            args.repair_report,
            EXPECTED_CHECKSUMS,
        )
        if args.repair_report is not None
        else None
    )

    reports, passed = audit_all_datasets(
        args.cache_directory,
        repair_plan,
    )

    if not passed:

        print(
            "\nImport withheld: source integrity "
            "issues require review."
        )

        print("Database records modified: 0")

        return 1

    if not args.apply:

        print("\nRead-only audit completed successfully.")

        print("Database records modified: 0")

        print("Use --apply to import after approval.")

        return 0

    import_datasets(
        args.cache_directory,
        reports,
        repair_plan,
    )

    return 0


if __name__ == "__main__":

    raise SystemExit(main())
