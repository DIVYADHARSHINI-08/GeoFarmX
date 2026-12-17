
"""
GeoFarmX administrative spatial hierarchy validator.

Validates permanently stored administrative boundary
geometries without changing database records.
"""

import argparse
import json

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.db.session import get_engine


COUNTRY_CODE = "IN"

BUNDLE_VERSION = "nwic_validation_v1"

AREA_SRID = 6933

MIN_COVERAGE_PERCENT = 99.0

MAX_OVERLAP_PERCENT = 0.01


PARAMETERS = {
    "country_code": COUNTRY_CODE,
    "bundle_version": BUNDLE_VERSION,
    "area_srid": AREA_SRID,
}


SCOPED_CTE = """
    WITH scoped AS MATERIALIZED (

        SELECT
            b.id,
            b.dataset_id,
            b.feature_code,
            b.name,
            b.parent_boundary_id,
            b.source_state_code,
            b.classification_review_required,
            b.is_lookup_candidate,
            b.geometry,
            d.admin_level

        FROM administrative_boundaries AS b

        JOIN administrative_boundary_datasets AS d
            ON b.dataset_id = d.id

        WHERE d.country_code = :country_code
          AND d.bundle_version = :bundle_version
    )
"""


PROJECTED_CTE = SCOPED_CTE + """
    ,

    projected AS MATERIALIZED (

        SELECT
            id,
            dataset_id,
            feature_code,
            name,
            parent_boundary_id,
            source_state_code,
            classification_review_required,
            is_lookup_candidate,
            admin_level,

            ST_Transform(
                geometry,
                :area_srid
            ) AS geom

        FROM scoped
    )
"""


class SpatialValidationError(RuntimeError):
    """Spatial validation failure."""


def require(condition, message):

    if not condition:

        raise SpatialValidationError(message)


def verify_inventory(connection):

    datasets = connection.execute(
        text("""
            SELECT
                admin_level,
                expected_feature_count,
                actual_feature_count,
                is_active

            FROM administrative_boundary_datasets

            WHERE country_code = :country_code
              AND bundle_version = :bundle_version

            ORDER BY admin_level
        """),
        PARAMETERS,
    ).mappings().all()

    require(
        len(datasets) == 3,
        "Expected exactly three dataset records.",
    )

    require(
        [row["admin_level"] for row in datasets]
        == [0, 1, 2],
        "Unexpected administrative levels.",
    )

    require(
        [
            row["actual_feature_count"]
            for row in datasets
        ] == [1, 36, 733],
        "Unexpected imported feature counts.",
    )

    require(
        all(
            row["expected_feature_count"]
            == row["actual_feature_count"]
            for row in datasets
        ),
        "Dataset feature count mismatch.",
    )

    require(
        all(
            not row["is_active"]
            for row in datasets
        ),
        "Candidate datasets must remain inactive.",
    )

    stored_counts = connection.execute(
        text(
            SCOPED_CTE + """
                SELECT
                    admin_level,
                    COUNT(*) AS feature_count

                FROM scoped

                GROUP BY admin_level

                ORDER BY admin_level
            """
        ),
        PARAMETERS,
    ).mappings().all()

    require(
        [
            (row["admin_level"], row["feature_count"])
            for row in stored_counts
        ] == [(0, 1), (1, 36), (2, 733)],
        "Physical boundary record count mismatch.",
    )

    print("Dataset inventory: PASSED")


def verify_parent_relationships(connection):

    issues = connection.execute(
        text(
            SCOPED_CTE + """
                SELECT
                    child.feature_code,
                    child.name,
                    child.admin_level,
                    parent.name AS parent_name

                FROM scoped AS child

                LEFT JOIN scoped AS parent
                    ON child.parent_boundary_id = parent.id

                WHERE

                    (
                        child.admin_level = 0
                        AND child.parent_boundary_id
                            IS NOT NULL
                    )

                    OR

                    (
                        child.admin_level > 0

                        AND (
                            parent.id IS NULL

                            OR parent.admin_level
                                IS DISTINCT FROM
                                child.admin_level - 1

                            OR (
                                child.admin_level = 2

                                AND child.source_state_code
                                    IS DISTINCT FROM
                                    parent.source_state_code
                            )
                        )
                    )
            """
        ),
        PARAMETERS,
    ).mappings().all()

    for issue in issues:

        print("PARENT ISSUE:", dict(issue))

    require(
        not issues,
        "Invalid administrative parent relationships.",
    )

    print("Parent relationship integrity: PASSED")


def verify_projected_geometries(connection):

    issues = connection.execute(
        text(
            PROJECTED_CTE + """
                SELECT
                    feature_code,
                    name,

                    ST_IsValidReason(geom)
                        AS validity_reason

                FROM projected

                WHERE NOT ST_IsValid(geom)
                   OR ST_IsEmpty(geom)
                   OR ST_Area(geom) <= 0
                   OR ST_SRID(geom) <> :area_srid
            """
        ),
        PARAMETERS,
    ).mappings().all()

    for issue in issues:

        print("GEOMETRY ISSUE:", dict(issue))

    require(
        not issues,
        "Invalid projected geometries detected.",
    )

    print(
        "Equal-area projected geometry "
        "validation: PASSED"
    )


def assess_spatial_relationships(connection):

    print("\nAssessing spatial hierarchy...")
    print("This operation may take several minutes.")

    rows = connection.execute(
        text(
            PROJECTED_CTE + """
                SELECT
                    child.feature_code,
                    child.name,
                    child.admin_level,

                    parent.name AS parent_name,

                    ST_Covers(
                        parent.geom,
                        child.geom
                    ) AS exact_coverage,

                    100.0 *

                    ST_Area(
                        ST_Intersection(
                            child.geom,
                            parent.geom
                        )
                    )

                    / NULLIF(
                        ST_Area(child.geom),
                        0
                    ) AS coverage_percent,

                    child.classification_review_required

                FROM projected AS child

                JOIN projected AS parent
                    ON child.parent_boundary_id = parent.id

                WHERE child.admin_level > 0

                ORDER BY
                    child.admin_level,
                    child.name,
                    child.feature_code
            """
        ),
        PARAMETERS,
    ).mappings().all()

    require(
        len(rows) == 769,
        "Expected exactly 769 child-parent relationships.",
    )

    results = []

    for row in rows:

        result = dict(row)

        coverage = result["coverage_percent"]

        require(
            coverage is not None,
            "Missing spatial coverage measurement.",
        )

        result["status"] = (
            "HIGH_CONSISTENCY"
            if coverage >= MIN_COVERAGE_PERCENT
            else "REVIEW_REQUIRED"
        )

        results.append(result)

        if result["status"] != "HIGH_CONSISTENCY":

            print(
                "REVIEW:",
                result["name"],
                "->",
                result["parent_name"],
                round(coverage, 6),
            )

    for level in (1, 2):

        selected = [
            row
            for row in results
            if row["admin_level"] == level
        ]

        counts = Counter(
            row["status"]
            for row in selected
        )

        print(
            f"\n===== ADM{level} -> "
            f"ADM{level - 1} ====="
        )

        print("Total relationships:", len(selected))

        for status, count in counts.items():

            print(f"{status}: {count}")

        print(
            "Minimum coverage percent:",
            round(
                min(
                    row["coverage_percent"]
                    for row in selected
                ),
                8,
            ),
        )

        print(
            "Exact coverage relationships:",
            sum(
                bool(row["exact_coverage"])
                for row in selected
            ),
        )

    return results


def assess_parent_coverage(connection):

    print("\nCalculating parent coverage and overlap...")
    print("Please wait.")

    rows = connection.execute(
        text(
            PROJECTED_CTE + """
                ,

                child_groups AS MATERIALIZED (

                    SELECT
                        parent_boundary_id,

                        COUNT(*) AS child_count,

                        SUM(
                            ST_Area(geom)
                        ) AS summed_child_area,

                        ST_Union(geom)
                            AS union_geom

                    FROM projected

                    WHERE admin_level > 0

                    GROUP BY parent_boundary_id
                )

                SELECT
                    parent.feature_code,
                    parent.name,
                    parent.admin_level,

                    groups.child_count,

                    ST_IsValid(
                        groups.union_geom
                    ) AS union_valid,

                    ST_Area(parent.geom)
                        / 1000000.0
                        AS parent_area_km2,

                    ST_Area(groups.union_geom)
                        / 1000000.0
                        AS union_area_km2,

                    100.0 *

                    ST_Area(
                        ST_Intersection(
                            parent.geom,
                            groups.union_geom
                        )
                    )

                    / NULLIF(
                        ST_Area(parent.geom),
                        0
                    ) AS parent_coverage_percent,

                    100.0 *

                    GREATEST(
                        0.0,

                        groups.summed_child_area

                        - ST_Area(
                            groups.union_geom
                        )
                    )

                    / NULLIF(
                        groups.summed_child_area,
                        0
                    ) AS excess_overlap_percent,

                    100.0 *

                    GREATEST(
                        0.0,

                        ST_Area(groups.union_geom)

                        - ST_Area(
                            ST_Intersection(
                                parent.geom,
                                groups.union_geom
                            )
                        )
                    )

                    / NULLIF(
                        ST_Area(groups.union_geom),
                        0
                    ) AS outside_parent_percent

                FROM child_groups AS groups

                JOIN projected AS parent
                    ON groups.parent_boundary_id = parent.id

                ORDER BY
                    parent.admin_level,
                    parent.name
            """
        ),
        PARAMETERS,
    ).mappings().all()

    require(
        len(rows) == 37,
        "Expected one country and 36 state parent groups.",
    )

    results = []

    for row in rows:

        result = dict(row)

        passed = (

            result["union_valid"]

            and result["parent_coverage_percent"]
                is not None

            and result["parent_coverage_percent"]
                >= MIN_COVERAGE_PERCENT

            and result["excess_overlap_percent"]
                is not None

            and result["excess_overlap_percent"]
                <= MAX_OVERLAP_PERCENT

            and result["outside_parent_percent"]
                is not None

            and result["outside_parent_percent"]
                <= 100.0 - MIN_COVERAGE_PERCENT
        )

        result["status"] = (
            "PASSED"
            if passed
            else "REVIEW_REQUIRED"
        )

        results.append(result)

        print(
            f"ADM{result['admin_level']} "
            f"{result['name']} | "
            f"children={result['child_count']} | "
            f"coverage="
            f"{result['parent_coverage_percent']:.6f}% | "
            f"overlap="
            f"{result['excess_overlap_percent']:.6f}% | "
            f"outside="
            f"{result['outside_parent_percent']:.6f}% | "
            f"{result['status']}"
        )

    return results


def verify_classification_reviews(connection):

    rows = connection.execute(
        text(
            SCOPED_CTE + """
                SELECT
                    feature_code,
                    name,
                    is_lookup_candidate

                FROM scoped

                WHERE classification_review_required

                ORDER BY feature_code
            """
        ),
        PARAMETERS,
    ).mappings().all()

    require(
        {
            row["feature_code"]
            for row in rows
        } == {
            "nwic:adm2:731",
            "nwic:adm2:732",
        },
        "Unexpected classification review features.",
    )

    require(
        all(
            not row["is_lookup_candidate"]
            for row in rows
        ),
        "Classification review feature is searchable.",
    )

    print("\n===== CLASSIFICATION REVIEWS =====")

    for row in rows:

        print(
            row["feature_code"],
            row["name"],
            "| Lookup candidate:",
            row["is_lookup_candidate"],
        )

    return [dict(row) for row in rows]


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Validate stored administrative hierarchies."
        )
    )

    parser.add_argument(
        "--report",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    engine = get_engine()

    require(
        engine.dialect.name == "postgresql",
        "PostgreSQL is required.",
    )

    with engine.connect() as connection:

        with connection.begin():

            connection.execute(
                text("SET TRANSACTION READ ONLY")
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

            verify_inventory(connection)

            verify_parent_relationships(connection)

            verify_projected_geometries(connection)

            relationships = (
                assess_spatial_relationships(
                    connection
                )
            )

            coverage = assess_parent_coverage(
                connection
            )

            classification = (
                verify_classification_reviews(
                    connection
                )
            )

    relationship_failures = sum(
        row["status"] != "HIGH_CONSISTENCY"
        for row in relationships
    )

    coverage_failures = sum(
        row["status"] != "PASSED"
        for row in coverage
    )

    passed = (
        relationship_failures == 0
        and coverage_failures == 0
    )

    summary = {
        "relationships_assessed": len(relationships),
        "relationship_failures": relationship_failures,
        "parent_groups_assessed": len(coverage),
        "coverage_failures": coverage_failures,
        "classification_reviews": len(classification),
        "spatial_validation_passed": passed,
        "production_activation_approved": False,
    }

    report = {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "country_code": COUNTRY_CODE,

        "bundle_version": BUNDLE_VERSION,

        "area_srid": AREA_SRID,

        "thresholds": {
            "minimum_coverage_percent": (
                MIN_COVERAGE_PERCENT
            ),
            "maximum_excess_overlap_percent": (
                MAX_OVERLAP_PERCENT
            ),
        },

        "summary": summary,

        "spatial_relationships": relationships,

        "parent_coverage": coverage,

        "classification_reviews": classification,
    }

    args.report.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.report.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )

    print("\n===== FINAL SPATIAL VALIDATION =====")

    for key, value in summary.items():

        print(f"{key}: {value}")

    print("\nReport saved:", args.report)

    print("Database changes: NONE")

    print(
        "Production activation: NOT APPROVED"
    )

    if not passed:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
