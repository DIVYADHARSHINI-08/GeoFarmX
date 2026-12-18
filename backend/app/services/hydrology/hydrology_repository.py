"""Governed, read-only PostGIS hydrological intelligence repository."""

from sqlalchemy import text
from shapely import from_wkb

from app.services.hydrology.hydrology_processing import (
    BasinFeature,
    analyze_field,
    validate_polygon,
)


REPOSITORY_VERSION = "hydrology_repository_v1"

SOURCE_CODE = "hydrobasins_global"

SUPPORTED_LEVELS = (6, 8)


LOOKUP_SQL = text("""
    WITH eligible_datasets AS (
        SELECT
            d.id,
            d.dataset_name,
            d.dataset_version,
            d.region,
            d.basin_level,
            d.archive_filename,
            d.download_url,
            d.sha256,
            d.expected_feature_count,
            d.actual_feature_count,
            d.license_name,
            d.license_url,
            d.license_status,
            d.license_checked_at,
            d.source_attribution,
            d.validation_status,
            d.provenance
        FROM hydrological_datasets d
        JOIN data_sources s
            ON d.source_id = s.id
        WHERE s.code = :source_code
          AND s.is_enabled = TRUE
          AND s.access_status = 'available'
          AND s.license_status = 'permitted'
          AND s.license_checked_at IS NOT NULL
          AND s.last_verified_at IS NOT NULL
          AND s.license_identifier IS NOT NULL
          AND length(trim(s.license_identifier)) > 0
          AND d.region = :region
          AND d.basin_level IN (6, 8)
          AND d.is_active = TRUE
          AND d.license_status = 'permitted'
          AND d.license_checked_at IS NOT NULL
          AND d.validation_status = 'validated'
          AND d.expected_feature_count > 0
          AND d.actual_feature_count =
              d.expected_feature_count
    ),
    compatible_datasets AS (
        SELECT *
        FROM eligible_datasets
        WHERE (
            SELECT COUNT(*)
            FROM eligible_datasets
        ) = 2
        AND (
            SELECT COUNT(DISTINCT basin_level)
            FROM eligible_datasets
        ) = 2
        AND (
            SELECT COUNT(DISTINCT dataset_version)
            FROM eligible_datasets
        ) = 1
    )
    SELECT
        d.id AS dataset_id,
        d.dataset_name,
        d.dataset_version,
        d.region,
        d.basin_level,
        d.archive_filename,
        d.download_url,
        d.sha256,
        d.expected_feature_count,
        d.actual_feature_count,
        d.license_name,
        d.license_url,
        d.license_status,
        d.license_checked_at,
        d.source_attribution,
        d.validation_status,
        d.provenance AS dataset_provenance,

        b.basin_id,
        b.pfaf_id,
        b.next_downstream_id,
        b.main_basin_id,
        b.sub_basin_area_km2,
        b.upstream_area_km2,
        b.endorheic_indicator,
        b.coastal_indicator,

        ST_AsBinary(b.geometry) AS basin_geometry,

        b.source_properties
            -> '_geofarmx_geometry_repair'
            AS geometry_repair

    FROM compatible_datasets d

    LEFT JOIN hydrological_basins b
        ON b.dataset_id = d.id

        AND ST_Intersects(
            b.geometry,
            ST_GeomFromWKB(
                decode(:field_wkb, 'hex'),
                4326
            )
        )

    ORDER BY
        d.basin_level,
        b.basin_id
""")


def dataset_metadata(row):

    provenance = row["dataset_provenance"]

    return {
        "dataset_id": str(row["dataset_id"]),
        "dataset_name": row["dataset_name"],
        "dataset_version": row["dataset_version"],
        "region": row["region"],
        "basin_level": row["basin_level"],
        "archive_filename": row["archive_filename"],
        "download_url": row["download_url"],
        "archive_sha256": row["sha256"],
        "expected_feature_count": (
            row["expected_feature_count"]
        ),
        "actual_feature_count": (
            row["actual_feature_count"]
        ),
        "license_name": row["license_name"],
        "license_url": row["license_url"],
        "license_status": row["license_status"],
        "license_checked_at": (
            row["license_checked_at"].isoformat()
        ),
        "attribution": row["source_attribution"],
        "validation_status": row["validation_status"],
        "repaired_feature_count": provenance.get(
            "repaired_feature_count"
        ),
        "repair_report_sha256": provenance.get(
            "repair_report_sha256"
        ),
    }


def extract_repair_metadata(value):

    if value is None:
        return None

    if not isinstance(value, dict):
        raise ValueError(
            "Invalid stored geometry repair provenance."
        )

    if value.get("screening_status") != "verified_repair":
        raise ValueError(
            "Unverified stored geometry repair."
        )

    if not value.get("repair_report_sha256"):
        raise ValueError(
            "Missing geometry repair report checksum."
        )

    allowed_fields = (
        "repair_version",
        "repair_method",
        "comparison_method",
        "repair_report_sha256",
        "original_geometry_sha256",
        "repaired_geometry_sha256",
        "original_validity_reason",
        "area_change_percent",
        "method_difference_percent",
        "maximum_bound_change_degrees",
        "screening_status",
        "original_archive_preserved",
        "ground_truth_validated",
    )

    return {
        key: value[key]
        for key in allowed_fields
        if key in value
    }


def not_configured_result(field, region):

    result = analyze_field(field, [])

    result["status"] = "not_configured"

    result["repository_version"] = (
        REPOSITORY_VERSION
    )

    result["source_code"] = SOURCE_CODE

    result["region"] = region

    result["dataset_provenance"] = []

    result["quality_flags"] = sorted({
        flag
        for flag in result["quality_flags"]
        if not flag.endswith(
            "_coverage_unavailable"
        )
    } | {
        "approved_compatible_datasets_unavailable",
    })

    for level in result["levels"]:

        level["status"] = "not_configured"

        level["combined_coverage_percent"] = None

        level["combined_intersection_area_m2"] = None

        level["overlapping_basin_area_m2"] = None

        level["uncovered_field_area_m2"] = None

    return result


def analyze_registered_field(
    session,
    field_geometry,
    *,
    region="asia",
):

    """
    Analyze an already-authorized WGS84 field boundary.

    This repository performs no authentication,
    database writes, source activation or network requests.

    The calling service must verify field ownership
    and retrieve the registered boundary.
    """

    if (
        not isinstance(region, str)
        or not region
        or len(region) > 50
        or not region.isascii()
        or not region[0].isalpha()
        or region != region.lower()
        or not all(
            character.isalnum()
            or character == "_"
            for character in region
        )
    ):

        raise ValueError(
            "Invalid hydrological dataset region."
        )

    field = validate_polygon(field_geometry)

    rows = session.execute(
        LOOKUP_SQL,
        {
            "source_code": SOURCE_CODE,
            "region": region,
            "field_wkb": field.wkb.hex(),
        },
    ).mappings().all()

    if not rows:

        return not_configured_result(
            field,
            region,
        )

    datasets = {}

    features = []

    repair_metadata = {}

    for row in rows:

        level = row["basin_level"]

        metadata = dataset_metadata(row)

        previous = datasets.get(level)

        if (
            previous is not None
            and previous["dataset_id"]
            != metadata["dataset_id"]
        ):

            return not_configured_result(
                field,
                region,
            )

        datasets[level] = metadata

        # LEFT JOIN preserves approved datasets
        # even when there are no intersecting basins.

        if row["basin_id"] is None:
            continue

        geometry = from_wkb(
            bytes(row["basin_geometry"])
        )

        feature = BasinFeature(
            level=level,
            basin_id=row["basin_id"],
            pfaf_id=row["pfaf_id"],
            geometry=geometry,
            next_downstream_id=(
                row["next_downstream_id"]
            ),
            main_basin_id=row["main_basin_id"],
            sub_basin_area_km2=(
                row["sub_basin_area_km2"]
            ),
            upstream_area_km2=(
                row["upstream_area_km2"]
            ),
            endorheic_indicator=(
                row["endorheic_indicator"]
            ),
            coastal_indicator=(
                row["coastal_indicator"]
            ),
        )

        features.append(feature)

        repair_metadata[
            (level, feature.basin_id)
        ] = extract_repair_metadata(
            row["geometry_repair"]
        )

    if set(datasets) != set(SUPPORTED_LEVELS):

        return not_configured_result(
            field,
            region,
        )

    versions = {
        dataset["dataset_version"]
        for dataset in datasets.values()
    }

    if len(versions) != 1:

        return not_configured_result(
            field,
            region,
        )

    result = analyze_field(
        field,
        features,
    )

    result["source_code"] = SOURCE_CODE

    result["region"] = region

    result["repository_version"] = (
        REPOSITORY_VERSION
    )

    result["dataset_provenance"] = [
        datasets[level]
        for level in SUPPORTED_LEVELS
    ]

    result["spatial_support"] = (
        "field_polygon_intersection"
    )

    flags = set(result["quality_flags"])

    for level_result in result["levels"]:

        level = level_result["level"]

        for basin in level_result["basins"]:

            repair = repair_metadata[
                (level, basin["basin_id"])
            ]

            basin["dataset_id"] = (
                datasets[level]["dataset_id"]
            )

            basin["geometry_repaired"] = (
                repair is not None
            )

            basin["geometry_repair"] = repair

            if repair is not None:

                flags.add(
                    "field_intersects_repaired_basin_geometry"
                )

    result["quality_flags"] = sorted(flags)

    return result
