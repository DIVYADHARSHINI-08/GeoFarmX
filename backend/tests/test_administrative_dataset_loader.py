"""
Administrative dataset loader validation tests.
"""

import hashlib
import json

import pytest

from app.services.administrative.dataset_loader import (
    DatasetValidationError,
    read_json,
    validate_geometry,
    validate_manifest,
)


def write_json(path, data):

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )


@pytest.fixture
def manifest_directory(tmp_path):

    entries = []

    for level in range(3):

        filename = f"ADM{level}.geojson"

        path = tmp_path / filename

        write_json(
            path,
            {
                "type": "FeatureCollection",
                "features": [],
            },
        )

        entries.append({
            "level": f"ADM{level}",
            "filename": filename,
            "expected_feature_count": 1,
            "actual_feature_count": 1,
            "crs": 4326,
            "sha256": hashlib.sha256(
                path.read_bytes()
            ).hexdigest(),
        })

    manifest = {
        "bundle_version": "nwic_validation_v1",
        "country_code": "IN",
        "output_crs": 4326,
        "production_activation_approved": False,
        "license_status": "unknown",
        "total_features": 3,
        "datasets": entries,
    }

    write_json(
        tmp_path / "manifest.json",
        manifest,
    )

    return tmp_path


def test_valid_manifest(manifest_directory):

    bundle = validate_manifest(
        manifest_directory
    )

    assert len(bundle.layers) == 3


def test_incorrect_crs_rejected(
    manifest_directory,
):

    path = manifest_directory / "manifest.json"

    manifest = json.loads(path.read_text())

    manifest["output_crs"] = 7755

    write_json(path, manifest)

    with pytest.raises(
        DatasetValidationError,
        match="EPSG:4326",
    ):

        validate_manifest(manifest_directory)


def test_activation_flag_rejected(
    manifest_directory,
):

    path = manifest_directory / "manifest.json"

    manifest = json.loads(path.read_text())

    manifest["production_activation_approved"] = True

    write_json(path, manifest)

    with pytest.raises(
        DatasetValidationError,
        match="activation",
    ):

        validate_manifest(manifest_directory)


def test_count_mismatch_rejected(
    manifest_directory,
):

    path = manifest_directory / "manifest.json"

    manifest = json.loads(path.read_text())

    manifest["total_features"] = 99

    write_json(path, manifest)

    with pytest.raises(
        DatasetValidationError,
        match="Total manifest feature count",
    ):

        validate_manifest(manifest_directory)


def test_path_traversal_rejected(
    manifest_directory,
):

    path = manifest_directory / "manifest.json"

    manifest = json.loads(path.read_text())

    manifest["datasets"][0]["filename"] = (
        "../ADM0.geojson"
    )

    write_json(path, manifest)

    with pytest.raises(
        DatasetValidationError,
        match="Unexpected filename",
    ):

        validate_manifest(manifest_directory)


def test_checksum_mismatch_rejected(tmp_path):

    path = tmp_path / "dataset.geojson"

    write_json(path, {"features": []})

    with pytest.raises(
        DatasetValidationError,
        match="Checksum mismatch",
    ):

        read_json(
            path,
            expected_sha256="0" * 64,
        )


def test_valid_geometry_structure():

    geometry = {
        "type": "MultiPolygon",
        "coordinates": [
            [
                [
                    [80.0, 13.0],
                    [80.1, 13.0],
                    [80.1, 13.1],
                    [80.0, 13.1],
                    [80.0, 13.0],
                ]
            ]
        ],
    }

    validate_geometry(
        geometry,
        "synthetic-test",
    )


def test_empty_geometry_rejected():

    with pytest.raises(
        DatasetValidationError,
        match="Empty geometry",
    ):

        validate_geometry(
            {
                "type": "MultiPolygon",
                "coordinates": [],
            },
            "synthetic-test",
        )


def test_nonfinite_json_rejected(tmp_path):

    path = tmp_path / "invalid.json"

    path.write_text(
        '{"coordinate": NaN}',
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetValidationError,
        match="Non-finite",
    ):

        read_json(path)