
"""
GeoFarmX administrative region identification service.

Uses database-backed administrative boundary resolution
by default.

Explicit local dataset paths remain supported for
controlled testing and legacy compatibility.
"""

import json

from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.schemas.location import (
    AdministrativeContext,
    AdministrativeDataset,
    AdministrativeRegion,
)

from app.services.administrative.database_region_resolver import (
    DatabaseAdministrativeRegionResolver,
)


PROJECT_ROOT = Path(
    __file__
).resolve().parents[3]


DEFAULT_DATASET_PATH = (
    PROJECT_ROOT
    / "data"
    / "location"
    / "admin_regions.geojson"
)


MAX_DATASET_BYTES = 5 * 1024 * 1024


class LocationDatasetError(RuntimeError):
    """Raised when administrative data cannot be processed."""


class AdministrativeRegionService:
    """Identifies administrative context using spatial coverage."""

    def __init__(
        self,
        session: Session,
        dataset_path: Path | None = None,
        *,
        allow_synthetic: bool = False,
    ) -> None:

        self.session = session

        self.dataset_path = (
            dataset_path
            if dataset_path is not None
            else DEFAULT_DATASET_PATH
        )

        self.allow_synthetic = allow_synthetic

        self.use_database = dataset_path is None

        self.database_resolver = (
            DatabaseAdministrativeRegionResolver(
                session=session,
                allow_synthetic=allow_synthetic,
            )
        )

    def load_dataset(
        self,
    ) -> AdministrativeDataset | None:
        """Load and validate the local dataset."""

        try:

            with self.dataset_path.open("rb") as file:

                content = file.read(
                    MAX_DATASET_BYTES + 1
                )

        except FileNotFoundError:

            return None

        except OSError:

            raise LocationDatasetError(
                "Administrative dataset is unavailable."
            ) from None

        if len(content) > MAX_DATASET_BYTES:

            raise LocationDatasetError(
                "Administrative dataset exceeds the size limit."
            )

        try:

            dataset = (
                AdministrativeDataset.model_validate_json(
                    content
                )
            )

        except ValidationError:

            raise LocationDatasetError(
                "Administrative dataset is invalid."
            ) from None

        if (
            dataset.metadata.is_synthetic
            and not self.allow_synthetic
        ):

            raise LocationDatasetError(
                "Synthetic administrative data is not permitted."
            )

        return dataset

    def resolve(
        self,
        boundary_id: UUID,
    ) -> AdministrativeContext:
        """Identify regions covering the field boundary."""

        # Default operational mode: PostGIS resolution.

        if self.use_database:

            try:

                return self.database_resolver.resolve(
                    boundary_id
                )

            except SQLAlchemyError:

                raise LocationDatasetError(
                    "Administrative database is unavailable."
                ) from None

        # Explicit local dataset mode:
        # retained for testing and legacy compatibility.

        dataset = self.load_dataset()

        if dataset is None:

            return AdministrativeContext(
                status="not_configured",
            )

        features = json.dumps(
            [
                feature.model_dump(mode="json")
                for feature in dataset.features
            ]
        )

        statement = text(
            """
            WITH regions AS (
                SELECT
                    feature -> 'properties' AS properties,

                    ST_SetSRID(
                        ST_GeomFromGeoJSON(
                            feature -> 'geometry'
                        ),
                        4326
                    ) AS geom

                FROM jsonb_array_elements(
                    CAST(:features AS jsonb)
                ) AS items(feature)
            ),

            checked AS (
                SELECT
                    properties,
                    geom,

                    ST_IsValid(geom)
                        AND NOT ST_IsEmpty(geom) AS valid

                FROM regions
            ),

            target AS (
                SELECT geometry

                FROM field_boundaries

                WHERE id = :boundary_id
            )

            SELECT
                checked.properties,
                checked.valid,

                CASE
                    WHEN checked.valid
                    THEN ST_Covers(
                        checked.geom,
                        target.geometry
                    )
                    ELSE FALSE
                END AS covers_field,

                CASE
                    WHEN checked.valid
                    THEN ST_Relate(
                        checked.geom,
                        target.geometry,
                        '2********'
                    )
                    ELSE FALSE
                END AS overlaps_interior

            FROM checked

            CROSS JOIN target
            """
        )

        rows = self.session.execute(
            statement,
            {
                "features": features,
                "boundary_id": boundary_id,
            },
        ).all()

        if any(not row.valid for row in rows):

            raise LocationDatasetError(
                "Administrative dataset contains invalid geometry."
            )

        candidates = [
            row
            for row in rows
            if row.overlaps_interior
        ]

        covering_regions = [
            row
            for row in rows
            if row.covers_field
        ]

        if len(candidates) > 1:

            return AdministrativeContext(
                status="ambiguous",
                source=dataset.metadata,
                candidate_count=len(candidates),
            )

        if len(covering_regions) == 1:

            region = AdministrativeRegion.model_validate(
                covering_regions[0].properties
            )

            return AdministrativeContext(
                status="resolved",
                region=region,
                source=dataset.metadata,
                candidate_count=len(candidates),
            )

        return AdministrativeContext(
            status="unresolved",
            source=dataset.metadata,
            candidate_count=len(candidates),
        )
