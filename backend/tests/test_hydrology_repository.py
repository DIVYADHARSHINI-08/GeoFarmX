"""Tests for governed hydrological repository behavior."""

from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from shapely.geometry import box

from app.services.hydrology.hydrology_repository import (
    analyze_registered_field,
    extract_repair_metadata,
)


FIELD = box(
    77.495,
    10.495,
    77.505,
    10.505,
)


def make_row(
    level,
    *,
    geometry=None,
    version="v1c",
    repaired=False,
):

    basin_id = (
        "4061148830"
        if level == 6
        else "4081150490"
    )

    pfaf_id = (
        "453802"
        if level == 6
        else "45380280"
    )

    return {
        "dataset_id": uuid4(),
        "dataset_name": "HydroBASINS",
        "dataset_version": version,
        "region": "asia",
        "basin_level": level,
        "archive_filename": f"level_{level}.zip",
        "download_url": "https://example.invalid/data",
        "sha256": "a" * 64,
        "expected_feature_count": 1,
        "actual_feature_count": 1,
        "license_name": "Synthetic test licence",
        "license_url": "https://example.invalid/license",
        "license_status": "permitted",
        "license_checked_at": datetime.now(
            timezone.utc
        ),
        "source_attribution": "Synthetic test data",
        "validation_status": "validated",
        "dataset_provenance": {
            "repaired_feature_count": (
                1 if repaired else 0
            ),
        },
        "basin_id": (
            basin_id
            if geometry is not None
            else None
        ),
        "pfaf_id": pfaf_id,
        "next_downstream_id": None,
        "main_basin_id": None,
        "sub_basin_area_km2": 100.0,
        "upstream_area_km2": 200.0,
        "endorheic_indicator": 0,
        "coastal_indicator": 0,
        "basin_geometry": (
            geometry.wkb
            if geometry is not None
            else None
        ),
        "geometry_repair": (
            {
                "repair_version": (
                    "hydrobasins_geometry_repair_v1"
                ),
                "repair_method": "linework",
                "repair_report_sha256": "b" * 64,
                "screening_status": "verified_repair",
                "ground_truth_validated": False,
            }
            if repaired
            else None
        ),
    }


def mock_session(rows):

    session = Mock()

    session.execute.return_value.mappings.return_value.all.return_value = rows

    return session


def test_unconfigured_source():

    result = analyze_registered_field(
        mock_session([]),
        FIELD,
    )

    assert result["status"] == "not_configured"

    assert result["dataset_provenance"] == []

    assert all(
        level["combined_coverage_percent"] is None
        for level in result["levels"]
    )


def test_complete_watershed_resolution():

    session = mock_session([
        make_row(6, geometry=FIELD),
        make_row(8, geometry=FIELD),
    ])

    result = analyze_registered_field(
        session,
        FIELD,
    )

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

    session.execute.assert_called_once()


def test_approved_datasets_without_coverage():

    result = analyze_registered_field(
        mock_session([
            make_row(6),
            make_row(8),
        ]),
        FIELD,
    )

    assert result["status"] == "no_data"

    assert len(result["dataset_provenance"]) == 2

    assert all(
        level["combined_coverage_percent"] == 0
        for level in result["levels"]
    )


def test_partial_coverage():

    half_field = box(
        77.495,
        10.495,
        77.5,
        10.505,
    )

    result = analyze_registered_field(
        mock_session([
            make_row(6, geometry=half_field),
            make_row(8, geometry=half_field),
        ]),
        FIELD,
    )

    assert result["status"] == "partial"


def test_missing_required_dataset():

    result = analyze_registered_field(
        mock_session([
            make_row(6, geometry=FIELD),
        ]),
        FIELD,
    )

    assert result["status"] == "not_configured"


def test_incompatible_dataset_versions():

    result = analyze_registered_field(
        mock_session([
            make_row(
                6,
                geometry=FIELD,
                version="v1c",
            ),
            make_row(
                8,
                geometry=FIELD,
                version="v2",
            ),
        ]),
        FIELD,
    )

    assert result["status"] == "not_configured"


def test_repair_provenance_preserved():

    result = analyze_registered_field(
        mock_session([
            make_row(
                6,
                geometry=FIELD,
                repaired=True,
            ),
            make_row(
                8,
                geometry=FIELD,
            ),
        ]),
        FIELD,
    )

    basin = result["levels"][0]["basins"][0]

    assert basin["geometry_repaired"] is True

    assert basin["geometry_repair"][
        "ground_truth_validated"
    ] is False

    assert (
        "field_intersects_repaired_basin_geometry"
        in result["quality_flags"]
    )


def test_unrepaired_geometry_not_mislabeled():

    result = analyze_registered_field(
        mock_session([
            make_row(6, geometry=FIELD),
            make_row(8, geometry=FIELD),
        ]),
        FIELD,
    )

    basin = result["levels"][0]["basins"][0]

    assert basin["geometry_repaired"] is False

    assert basin["geometry_repair"] is None


def test_boundary_contact_not_counted_as_coverage():

    touching = box(
        77.505,
        10.495,
        77.515,
        10.505,
    )

    result = analyze_registered_field(
        mock_session([
            make_row(
                6,
                geometry=touching,
            ),
            make_row(
                8,
                geometry=touching,
            ),
        ]),
        FIELD,
    )

    assert result["status"] == "no_data"


def test_unverified_repair_rejected():

    with pytest.raises(ValueError):

        extract_repair_metadata({
            "screening_status": "unverified",
        })


def test_repair_without_report_rejected():

    with pytest.raises(ValueError):

        extract_repair_metadata({
            "screening_status": "verified_repair",
        })


def test_invalid_region_rejected():

    session = mock_session([])

    with pytest.raises(ValueError):

        analyze_registered_field(
            session,
            FIELD,
            region="../invalid",
        )

    session.execute.assert_not_called()


def test_invalid_geometry_rejected():

    session = mock_session([])

    with pytest.raises(ValueError):

        analyze_registered_field(
            session,
            {
                "type": "Point",
                "coordinates": [77.5, 10.5],
            },
        )

    session.execute.assert_not_called()


def test_internal_provenance_not_exposed():

    row = make_row(
        6,
        geometry=FIELD,
    )

    row["dataset_provenance"]["local_asset_path"] = (
        "internal/private/archive.zip"
    )

    result = analyze_registered_field(
        mock_session([
            row,
            make_row(8, geometry=FIELD),
        ]),
        FIELD,
    )

    assert "local_asset_path" not in (
        result["dataset_provenance"][0]
    )
