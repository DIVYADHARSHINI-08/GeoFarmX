"""Local HydroBASINS archive adapter with source provenance."""

import hashlib
import math
import shutil
import tempfile
import zipfile

from pathlib import Path

import shapefile

from pyproj import CRS

from shapely.geometry import box, shape

from app.services.hydrology.hydrology_processing import (
    BasinFeature,
    SUPPORTED_LEVELS,
    analyze_field,
    validate_basin,
    validate_polygon,
)


ADAPTER_VERSION = "hydrobasins_adapter_v1"

DATASET_VERSION = "v1c"

REGION = "asia"

BASE_URL = (
    "https://data.hydrosheds.org/file/"
    "hydrobasins/standard/"
)

MAX_ARCHIVE_BYTES = 150 * 1024 * 1024

MAX_EXTRACTED_BYTES = 500 * 1024 * 1024

REQUIRED_FIELDS = {
    "HYBAS_ID",
    "PFAF_ID",
    "NEXT_DOWN",
    "MAIN_BAS",
    "SUB_AREA",
    "UP_AREA",
    "ENDO",
    "COAST",
}


class HydroBASINSAdapterError(ValueError):

    """HydroBASINS source data validation failure."""


def archive_filename(level):

    if level not in SUPPORTED_LEVELS:

        raise HydroBASINSAdapterError(
            "Unsupported basin level."
        )

    return f"hybas_as_lev{level:02d}_v1c.zip"


def sha256_file(path):

    digest = hashlib.sha256()

    with Path(path).open("rb") as handle:

        for chunk in iter(
            lambda: handle.read(1024 * 1024),
            b"",
        ):

            digest.update(chunk)

    return digest.hexdigest()


def optional_identifier(value):

    if value is None or value == "":

        return None

    result = str(value).strip()

    if not result.isascii() or not result.isdigit():

        raise HydroBASINSAdapterError(
            "Invalid source identifier."
        )

    return result


def optional_float(value):

    if value is None or value == "":

        return None

    result = float(value)

    if not math.isfinite(result) or result < 0:

        raise HydroBASINSAdapterError(
            "Invalid basin area attribute."
        )

    return result


def optional_integer(value):

    if value is None or value == "":

        return None

    numeric = float(value)

    if (
        not math.isfinite(numeric)
        or not numeric.is_integer()
    ):

        raise HydroBASINSAdapterError(
            "Invalid integer source attribute."
        )

    return int(numeric)


def extract_components(
    archive_path,
    level,
    directory,
):

    stem = Path(
        archive_filename(level)
    ).stem

    with zipfile.ZipFile(
        archive_path
    ) as archive:

        members = archive.infolist()

        if sum(
            member.file_size
            for member in members
        ) > MAX_EXTRACTED_BYTES:

            raise HydroBASINSAdapterError(
                "Uncompressed archive size exceeds limit."
            )

        if archive.testzip() is not None:

            raise HydroBASINSAdapterError(
                "Archive CRC integrity check failed."
            )

        for extension in (
            ".shp",
            ".shx",
            ".dbf",
            ".prj",
        ):

            expected = stem + extension

            matches = [
                member
                for member in members
                if Path(
                    member.filename
                ).name.lower() == expected.lower()
            ]

            if len(matches) != 1:

                raise HydroBASINSAdapterError(
                    f"Missing or duplicate component: {expected}"
                )

            destination = (
                Path(directory) / expected
            )

            with archive.open(
                matches[0]
            ) as source:

                with destination.open("wb") as output:

                    shutil.copyfileobj(
                        source,
                        output,
                    )

    return Path(directory) / stem


def read_basin_candidates(
    archive_path,
    level,
    field_geometry,
    *,
    expected_sha256=None,
):

    field = validate_polygon(
        field_geometry
    )

    archive = Path(archive_path)

    expected_name = archive_filename(level)

    if archive.name.lower() != expected_name.lower():

        raise HydroBASINSAdapterError(
            "Unexpected archive filename."
        )

    if not archive.is_file():

        raise HydroBASINSAdapterError(
            "HydroBASINS archive unavailable."
        )

    size = archive.stat().st_size

    if size <= 0 or size > MAX_ARCHIVE_BYTES:

        raise HydroBASINSAdapterError(
            "Invalid archive size."
        )

    checksum = sha256_file(archive)

    if (
        expected_sha256 is not None
        and checksum.lower()
        != expected_sha256.lower()
    ):

        raise HydroBASINSAdapterError(
            "Archive SHA256 verification failed."
        )

    features = []

    with tempfile.TemporaryDirectory() as directory:

        try:

            stem = extract_components(
                archive,
                level,
                directory,
            )

        except zipfile.BadZipFile as error:

            raise HydroBASINSAdapterError(
                "Invalid HydroBASINS ZIP archive."
            ) from error

        projection = CRS.from_wkt(
            stem.with_suffix(".prj").read_text(
                encoding="utf-8-sig"
            )
        )

        if not projection.equals(
            CRS.from_epsg(4326),
            ignore_axis_order=True,
        ):

            raise HydroBASINSAdapterError(
                "Unexpected HydroBASINS CRS."
            )

        with shapefile.Reader(
            str(stem.with_suffix(".shp"))
        ) as reader:

            if reader.shapeType != shapefile.POLYGON:

                raise HydroBASINSAdapterError(
                    "Unexpected shapefile geometry type."
                )

            feature_count = len(reader)

            columns = [
                definition[0].upper()
                for definition in reader.fields[1:]
            ]

            if not REQUIRED_FIELDS <= set(columns):

                raise HydroBASINSAdapterError(
                    "Required hydrological attributes missing."
                )

            for item in reader.iterShapeRecords():

                bounds = getattr(
                    item.shape,
                    "bbox",
                    None,
                )

                if not bounds:

                    continue

                if not box(*bounds).intersects(field):

                    continue

                geometry = shape(
                    item.shape.__geo_interface__
                )

                validate_polygon(geometry)

                if not geometry.intersects(field):

                    continue

                values = dict(
                    zip(columns, item.record)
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

                features.append(feature)

    provenance = {
        "source_code": "hydrobasins_global",
        "provider": "HydroSHEDS",
        "dataset_name": "HydroBASINS",
        "dataset_version": DATASET_VERSION,
        "region": REGION,
        "basin_level": level,
        "archive_filename": expected_name,
        "source_url": BASE_URL + expected_name,
        "archive_sha256": checksum,
        "archive_size_bytes": size,
        "source_crs": "EPSG:4326",
        "dataset_feature_count": feature_count,
        "candidate_feature_count": len(features),
        "archive_crc_verified": True,
        "expected_checksum_verified": (
            expected_sha256 is not None
        ),
        "adapter_version": ADAPTER_VERSION,
        "network_download_performed": False,
        "attribution": (
            "HydroBASINS, HydroSHEDS; "
            "Lehner and Grill (2013)"
        ),
    }

    return features, provenance


def analyze_cached_field(
    field_geometry,
    cache_directory,
    *,
    expected_checksums=None,
):

    field = validate_polygon(
        field_geometry
    )

    directory = Path(cache_directory)

    checksums = expected_checksums or {}

    features = []

    provenance = []

    for level in SUPPORTED_LEVELS:

        archive = directory / archive_filename(
            level
        )

        candidates, metadata = read_basin_candidates(
            archive,
            level,
            field,
            expected_sha256=checksums.get(level),
        )

        features.extend(candidates)

        provenance.append(metadata)

    analysis = analyze_field(
        field,
        features,
    )

    return {
        "analysis": analysis,
        "dataset_provenance": provenance,
        "adapter_version": ADAPTER_VERSION,
        "network_download_performed": False,
    }
