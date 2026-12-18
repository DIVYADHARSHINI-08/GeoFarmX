import hashlib
import json
import zipfile

import pytest
import shapefile

from pyproj import CRS

from shapely.geometry import box

from app.services.hydrology.hydrobasins_adapter import (
    HydroBASINSAdapterError,
    analyze_cached_field,
    archive_filename,
    optional_float,
    optional_integer,
    read_basin_candidates,
)


FIELD = box(
    77.495,
    10.495,
    77.505,
    10.505,
)


def make_archive(
    directory,
    level=6,
    crs="EPSG:4326",
    omit_projection=False,
):

    stem = (
        directory
        / f"hybas_as_lev{level:02d}_v1c"
    )

    with shapefile.Writer(
        str(stem),
        shapeType=shapefile.POLYGON,
    ) as writer:

        writer.field("HYBAS_ID", "C", size=10)
        writer.field("PFAF_ID", "C", size=12)
        writer.field("NEXT_DOWN", "C", size=10)
        writer.field("MAIN_BAS", "C", size=10)
        writer.field("SUB_AREA", "F", size=18, decimal=3)
        writer.field("UP_AREA", "F", size=18, decimal=3)
        writer.field("ENDO", "N", size=2)
        writer.field("COAST", "N", size=2)

        writer.poly([[
            [77.49, 10.49],
            [77.49, 10.51],
            [77.51, 10.51],
            [77.51, 10.49],
            [77.49, 10.49],
        ]])

        writer.record(
            "4061148830" if level == 6 else "4080000001",
            "453802" if level == 6 else "45380280",
            "0",
            "4061148830",
            100.0,
            200.0,
            0,
            0,
        )

    stem.with_suffix(".prj").write_text(
        CRS.from_user_input(crs).to_wkt(),
        encoding="utf-8",
    )

    archive = directory / archive_filename(level)

    with zipfile.ZipFile(
        archive,
        "w",
    ) as output:

        for extension in (
            ".shp",
            ".shx",
            ".dbf",
            ".prj",
        ):

            if (
                extension == ".prj"
                and omit_projection
            ):

                continue

            path = stem.with_suffix(
                extension
            )

            output.write(
                path,
                arcname=path.name,
            )

    return archive


def test_archive_filename():

    assert archive_filename(6) == (
        "hybas_as_lev06_v1c.zip"
    )


def test_unsupported_level_rejected():

    with pytest.raises(HydroBASINSAdapterError):

        archive_filename(99)


def test_real_shapefile_structure_reading(tmp_path):

    archive = make_archive(tmp_path)

    features, metadata = read_basin_candidates(
        archive,
        6,
        FIELD,
    )

    assert len(features) == 1

    assert features[0].basin_id == "4061148830"

    assert features[0].upstream_area_km2 == 200

    assert metadata["dataset_feature_count"] == 1

    assert metadata["archive_crc_verified"] is True


def test_spatial_candidate_filtering(tmp_path):

    archive = make_archive(tmp_path)

    features, metadata = read_basin_candidates(
        archive,
        6,
        box(80, 13, 80.01, 13.01),
    )

    assert features == []

    assert metadata["candidate_feature_count"] == 0


def test_checksum_validation(tmp_path):

    archive = make_archive(tmp_path)

    checksum = hashlib.sha256(
        archive.read_bytes()
    ).hexdigest()

    features, metadata = read_basin_candidates(
        archive,
        6,
        FIELD,
        expected_sha256=checksum,
    )

    assert metadata[
        "expected_checksum_verified"
    ] is True


def test_incorrect_checksum_rejected(tmp_path):

    archive = make_archive(tmp_path)

    with pytest.raises(
        HydroBASINSAdapterError,
        match="SHA256",
    ):

        read_basin_candidates(
            archive,
            6,
            FIELD,
            expected_sha256="0" * 64,
        )


def test_missing_archive_rejected(tmp_path):

    with pytest.raises(
        HydroBASINSAdapterError,
        match="unavailable",
    ):

        read_basin_candidates(
            tmp_path / archive_filename(6),
            6,
            FIELD,
        )


def test_missing_projection_rejected(tmp_path):

    archive = make_archive(
        tmp_path,
        omit_projection=True,
    )

    with pytest.raises(HydroBASINSAdapterError):

        read_basin_candidates(
            archive,
            6,
            FIELD,
        )


def test_wrong_crs_rejected(tmp_path):

    archive = make_archive(
        tmp_path,
        crs="EPSG:3857",
    )

    with pytest.raises(
        HydroBASINSAdapterError,
        match="CRS",
    ):

        read_basin_candidates(
            archive,
            6,
            FIELD,
        )


def test_corrupt_zip_rejected(tmp_path):

    archive = tmp_path / archive_filename(6)

    archive.write_bytes(
        b"not a valid ZIP archive"
    )

    with pytest.raises(HydroBASINSAdapterError):

        read_basin_candidates(
            archive,
            6,
            FIELD,
        )


def test_missing_attributes_preserved():

    assert optional_float(None) is None

    assert optional_integer(None) is None

    assert optional_float(0) == 0


def test_nonfinite_area_rejected():

    with pytest.raises(HydroBASINSAdapterError):

        optional_float(float("nan"))


def test_complete_adapter_integration(tmp_path):

    make_archive(tmp_path, level=6)

    make_archive(tmp_path, level=8)

    result = analyze_cached_field(
        FIELD,
        tmp_path,
    )

    assert result["analysis"]["status"] == "complete"

    assert len(
        result["dataset_provenance"]
    ) == 2

    assert result[
        "network_download_performed"
    ] is False

    assert json.dumps(
        result,
        allow_nan=False,
    )
