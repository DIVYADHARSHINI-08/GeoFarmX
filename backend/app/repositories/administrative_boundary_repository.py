
"""
GeoFarmX administrative boundary repository.

Provides read-only access to eligible administrative
datasets and whole-field spatial matches.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


ELIGIBLE_DATASETS_CTE = """
    WITH eligible_datasets AS (

        SELECT
            d.id AS dataset_id,
            d.source_id,
            d.country_code,
            d.admin_level,
            d.dataset_name,
            d.bundle_version,
            d.reference_year,
            d.license_name,
            d.metadata_url,
            d.sha256,

            s.code AS source_code,
            s.provider,

            (
                d.provenance -> 'is_synthetic'
                = 'true'::jsonb
            ) AS is_synthetic

        FROM administrative_boundary_datasets AS d

        JOIN data_sources AS s
            ON d.source_id = s.id

        WHERE d.is_active

          AND d.validation_status = 'validated'

          AND d.license_status = 'permitted'

          AND d.license_checked_at IS NOT NULL

          AND d.actual_feature_count
                = d.expected_feature_count

          AND d.actual_feature_count > 0

          AND NULLIF(
                BTRIM(d.bundle_version),
                ''
              ) IS NOT NULL

          AND s.is_enabled

          AND s.category = 'administrative'

          AND s.access_status = 'available'

          AND s.license_status = 'permitted'

          AND s.license_checked_at IS NOT NULL

          AND NULLIF(
                BTRIM(s.license_identifier),
                ''
              ) IS NOT NULL

          AND (
                s.coverage_scope = 'global'

                OR s.country_code = d.country_code
              )

          AND (
                CAST(:country_code AS text) IS NULL

                OR d.country_code =
                    CAST(:country_code AS text)
              )

          AND (

                d.provenance -> 'is_synthetic'
                    = 'false'::jsonb

                OR (

                    CAST(
                        :allow_synthetic AS boolean
                    )

                    AND d.provenance -> 'is_synthetic'
                        = 'true'::jsonb
                )
              )
    )
"""


LIST_DATASETS_SQL = text(
    ELIGIBLE_DATASETS_CTE + """
        SELECT *

        FROM eligible_datasets

        ORDER BY
            country_code,
            admin_level,
            bundle_version,
            dataset_id
    """
)


SPATIAL_CANDIDATES_SQL = text(
    ELIGIBLE_DATASETS_CTE + """
        ,

        target AS MATERIALIZED (

            SELECT geometry

            FROM field_boundaries

            WHERE id = :boundary_id
        )

        SELECT

            d.dataset_id,
            d.source_id,
            d.source_code,
            d.country_code,
            d.admin_level,
            d.dataset_name,
            d.bundle_version,
            d.reference_year,
            d.license_name,
            d.metadata_url,
            d.sha256,
            d.provider,
            d.is_synthetic,

            b.id AS admin_boundary_id,
            b.feature_code,
            b.name,
            b.parent_boundary_id,
            b.quality_status,
            b.classification_review_required,
            b.feature_metadata,

            (
                b.is_lookup_candidate

                AND NOT
                    b.classification_review_required

                AND b.quality_status = 'validated'
            ) AS can_resolve,

            ST_Covers(
                b.geometry,
                target.geometry
            ) AS covers_field

        FROM eligible_datasets AS d

        JOIN administrative_boundaries AS b
            ON b.dataset_id = d.dataset_id

        CROSS JOIN target

        WHERE b.geometry && target.geometry

          AND ST_Relate(
                b.geometry,
                target.geometry,
                '2********'
              )

        ORDER BY
            d.admin_level,
            b.feature_code,
            d.dataset_id
    """
)


class AdministrativeBoundaryRepository:
    """
    Read-only administrative dataset access.

    Ownership verification remains the responsibility
    of the upstream location service.

    The repository never activates datasets or commits
    transactions.
    """

    def __init__(
        self,
        session: Session,
        *,
        allow_synthetic: bool = False,
    ) -> None:

        self.session = session

        self.allow_synthetic = allow_synthetic

    def list_eligible_datasets(
        self,
        country_code: str | None = None,
    ) -> list[dict]:
        """
        Return datasets satisfying source and dataset
        governance requirements.
        """

        rows = self.session.execute(
            LIST_DATASETS_SQL,
            {
                "country_code": country_code,
                "allow_synthetic": (
                    self.allow_synthetic
                ),
            },
        ).mappings().all()

        return [
            dict(row)
            for row in rows
        ]

    def find_spatial_candidates(
        self,
        boundary_id: UUID,
        *,
        country_code: str | None = None,
    ) -> list[dict]:
        """
        Find administrative geometries having positive
        interior overlap with a stored field boundary.

        Whole-field coverage is reported separately.

        Restricted features are returned internally
        as non-resolvable blockers so their overlap
        cannot cause false administrative assignment.
        """

        rows = self.session.execute(
            SPATIAL_CANDIDATES_SQL,
            {
                "boundary_id": boundary_id,
                "country_code": country_code,
                "allow_synthetic": (
                    self.allow_synthetic
                ),
            },
        ).mappings().all()

        return [
            dict(row)
            for row in rows
        ]
