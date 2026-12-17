
"""
GeoFarmX administrative dataset validation approval.

Records technical spatial validation without granting
licensing approval or production activation.
"""

import argparse
import json

from datetime import datetime, timezone

from sqlalchemy import text

from app.db.session import get_engine

from app.services.administrative.spatial_validator import (
    PARAMETERS,
    MIN_COVERAGE_PERCENT,
    MAX_OVERLAP_PERCENT,
    require,
    verify_inventory,
    verify_parent_relationships,
    verify_projected_geometries,
    assess_spatial_relationships,
    assess_parent_coverage,
    verify_classification_reviews,
)


def approve_spatial_validation(connection):

    require(
        connection.in_transaction(),
        "An active database transaction is required.",
    )

    require(
        connection.scalar(
            text("SELECT current_database()")
        ) == "geofarmx",
        "Unexpected database.",
    )

    require(
        connection.scalar(
            text("SELECT current_user")
        ) == "geofarmx_app",
        "Unexpected database user.",
    )

    connection.execute(
        text("SET LOCAL lock_timeout = '5s'")
    )

    # Prevent concurrent changes during validation.

    connection.execute(
        text("LOCK TABLE data_sources IN SHARE MODE")
    )

    connection.execute(
        text("""
            LOCK TABLE
                administrative_boundary_datasets,
                administrative_boundaries
            IN SHARE ROW EXCLUSIVE MODE
        """)
    )

    source_count = connection.scalar(
        text("""
            SELECT COUNT(*)

            FROM administrative_boundary_datasets AS d

            JOIN data_sources AS s
                ON d.source_id = s.id

            WHERE d.country_code = :country_code
              AND d.bundle_version = :bundle_version
              AND s.code = 'nwic_india_administrative'
              AND NOT s.is_enabled
              AND NOT d.is_active
              AND d.license_status = 'unknown'
              AND d.validation_status IN (
                    'pending',
                    'validated'
              )
        """),
        PARAMETERS,
    )

    require(
        source_count == 3,
        "Dataset governance requirements not satisfied.",
    )

    # Revalidate actual database records before approval.

    verify_inventory(connection)

    verify_parent_relationships(connection)

    verify_projected_geometries(connection)

    relationships = assess_spatial_relationships(
        connection
    )

    coverage = assess_parent_coverage(
        connection
    )

    classification = verify_classification_reviews(
        connection
    )

    require(
        all(
            row["status"] == "HIGH_CONSISTENCY"
            for row in relationships
        ),
        "Spatial relationship validation failed.",
    )

    require(
        all(
            row["status"] == "PASSED"
            for row in coverage
        ),
        "Parent coverage validation failed.",
    )

    require(
        len(classification) == 2,
        "Classification review count mismatch.",
    )

    validation_evidence = {

        "verified_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "validator": "spatial_validator_v1",

        "relationships_assessed": len(
            relationships
        ),

        "relationship_failures": 0,

        "parent_groups_assessed": len(
            coverage
        ),

        "coverage_failures": 0,

        "minimum_coverage_threshold": (
            MIN_COVERAGE_PERCENT
        ),

        "maximum_overlap_threshold": (
            MAX_OVERLAP_PERCENT
        ),

        "minimum_measured_coverage": min(
            row["coverage_percent"]
            for row in relationships
        ),

        "exact_coverage_relationships": sum(
            bool(row["exact_coverage"])
            for row in relationships
        ),

        "maximum_measured_overlap": max(
            row["excess_overlap_percent"]
            for row in coverage
        ),

        "classification_reviews": len(
            classification
        ),

        "spatial_validation_passed": True,

        "production_activation_approved": False,
    }

    # Record validation for eligible boundary features.

    feature_result = connection.execute(
        text("""
            UPDATE administrative_boundaries AS b

            SET quality_status = 'validated'

            FROM administrative_boundary_datasets AS d

            WHERE b.dataset_id = d.id

              AND d.country_code = :country_code

              AND d.bundle_version = :bundle_version

              AND NOT d.is_active

              AND b.is_lookup_candidate

              AND NOT b.classification_review_required

              AND b.quality_status IN (
                    'validated_candidate',
                    'validated'
              )
        """),
        PARAMETERS,
    )

    require(
        feature_result.rowcount == 768,
        "Unexpected validated feature count.",
    )

    # Record dataset-level technical validation.

    dataset_result = connection.execute(
        text("""
            UPDATE administrative_boundary_datasets

            SET

                validation_status = 'validated',

                provenance = provenance ||
                    CAST(:validation_evidence AS jsonb),

                quality_notes = :quality_notes

            WHERE country_code = :country_code

              AND bundle_version = :bundle_version

              AND NOT is_active

              AND license_status = 'unknown'
        """),
        {
            **PARAMETERS,

            "validation_evidence": json.dumps(
                {
                    "spatial_validation": (
                        validation_evidence
                    )
                },
                allow_nan=False,
            ),

            "quality_notes": (
                "Passed stored spatial hierarchy, "
                "geometry and parent coverage checks "
                "using project-defined area thresholds. "
                "Exact containment is not guaranteed "
                "for every district. Two district "
                "features remain under classification "
                "review. Public-use licensing is pending. "
                "Production activation is not approved. "
                "ADM0 represents derived administrative "
                "coverage, not an authoritative "
                "international boundary."
            ),
        },
    )

    require(
        dataset_result.rowcount == 3,
        "Unexpected updated dataset count.",
    )

    return validation_evidence


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Record administrative spatial validation."
        )
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist technical validation approval.",
    )

    args = parser.parse_args()

    if not args.apply:

        parser.error(
            "--apply is required to persist validation."
        )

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
        "Only the local database is permitted.",
    )

    with engine.begin() as connection:

        result = approve_spatial_validation(
            connection
        )

    print("\n===== VALIDATION APPROVAL =====")

    for key, value in result.items():

        print(f"{key}: {value}")

    print("\nValidated datasets: 3")
    print("Validated boundary features: 768")
    print("Classification review features: 2")

    print("\nTransaction committed.")

    print("License status unchanged.")
    print("Datasets remain inactive.")
    print("Production activation: NOT APPROVED")


if __name__ == "__main__":

    main()
