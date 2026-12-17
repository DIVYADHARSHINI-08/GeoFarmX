"""
Administrative boundary dataset bundle loader.

Validates local NWIC candidate bundles before database import.
No database records are created or modified by this module.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re

from dataclasses import dataclass
from pathlib import Path
from typing import Any


MAX_LAYER_BYTES = 256 * 1024 * 1024

MAX_METADATA_BYTES = 2 * 1024 * 1024

SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class DatasetValidationError(ValueError):
    """Raised when a dataset bundle fails validation."""


@dataclass(frozen=True)
class LayerSpec:

    level: int
    filename: str
    feature_count: int
    sha256: str


@dataclass(frozen=True)
class ValidatedBundle:

    root: Path
    manifest: dict[str, Any]
    layers: tuple[LayerSpec, ...]


def require(condition: bool, message: str) -> None:

    if not condition:
        raise DatasetValidationError(message)


def reject_nonfinite(value: str):

    raise DatasetValidationError(
        f"Non-finite JSON value: {value}"
    )


def valid_sha256(value: Any) -> bool:

    return (
        isinstance(value, str)
        and SHA256_PATTERN.fullmatch(value) is not None
    )


def file_sha256(path: Path) -> str:

    with path.open("rb") as file:

        return hashlib.file_digest(
            file,
            "sha256",
        ).hexdigest()


def read_json(
    path: Path,
    maximum_bytes: int = MAX_METADATA_BYTES,
    expected_sha256: str | None = None,
) -> Any:

    require(
        path.is_file(),
        f"Missing file: {path}",
    )

    require(
        path.stat().st_size <= maximum_bytes,
        f"File exceeds permitted size: {path.name}",
    )

    raw = path.read_bytes()

    require(
        len(raw) <= maximum_bytes,
        f"File exceeds permitted size: {path.name}",
    )

    if expected_sha256 is not None:

        actual = hashlib.sha256(raw).hexdigest()

        require(
            actual == expected_sha256,
            f"Checksum mismatch: {path.name}",
        )

    try:

        return json.loads(
            raw,
            parse_constant=reject_nonfinite,
        )

    except (
        json.JSONDecodeError,
        UnicodeDecodeError,
    ) as error:

        raise DatasetValidationError(
            f"Invalid JSON: {path.name}"
        ) from error


def validate_manifest(root: Path) -> ValidatedBundle:

    manifest = read_json(
        root / "manifest.json"
    )

    require(
        isinstance(manifest, dict),
        "Manifest must be a JSON object.",
    )

    require(
        manifest.get("bundle_version")
        == "nwic_validation_v1",
        "Unsupported bundle version.",
    )

    require(
        manifest.get("country_code") == "IN",
        "Unexpected country code.",
    )

    require(
        manifest.get("output_crs") == 4326,
        "Bundle CRS must be EPSG:4326.",
    )

    require(
        manifest.get("production_activation_approved")
        is False,
        "Candidate bundle must not approve activation.",
    )

    require(
        manifest.get("license_status") == "unknown",
        "Unexpected candidate license status.",
    )

    entries = manifest.get("datasets")

    require(
        isinstance(entries, list)
        and len(entries) == 3,
        "Exactly three administrative layers required.",
    )

    layers = []

    for level in range(3):

        matches = [
            item
            for item in entries
            if isinstance(item, dict)
            and item.get("level") == f"ADM{level}"
        ]

        require(
            len(matches) == 1,
            f"Missing or duplicate ADM{level} entry.",
        )

        entry = matches[0]

        filename = f"ADM{level}.geojson"

        require(
            entry.get("filename") == filename,
            f"Unexpected filename for ADM{level}.",
        )

        require(
            entry.get("crs") == 4326,
            f"Invalid CRS in ADM{level}.",
        )

        count = entry.get("expected_feature_count")

        require(
            type(count) is int and count > 0,
            f"Invalid feature count for ADM{level}.",
        )

        require(
            count == entry.get("actual_feature_count"),
            f"Manifest count mismatch for ADM{level}.",
        )

        checksum = entry.get("sha256")

        require(
            valid_sha256(checksum),
            f"Invalid checksum for ADM{level}.",
        )

        layers.append(
            LayerSpec(
                level=level,
                filename=filename,
                feature_count=count,
                sha256=checksum,
            )
        )

    require(
        layers[0].feature_count == 1,
        "Derived ADM0 must contain one feature.",
    )

    require(
        manifest.get("total_features")
        == sum(layer.feature_count for layer in layers),
        "Total manifest feature count mismatch.",
    )

    return ValidatedBundle(
        root=root.resolve(),
        manifest=manifest,
        layers=tuple(layers),
    )


def verify_original_sources(
    bundle: ValidatedBundle,
) -> None:

    audit = bundle.root.parent

    expected = {

        "ADM1_nwic.zip":
            audit / "alternatives" / "ADM1_nwic.zip",

        "ADM2_nwic.zip":
            audit / "alternatives" / "ADM2_nwic.zip",

        "ADM0_nwic_derived_candidate.geojson":
            audit / "ADM0_nwic_derived_candidate.geojson",
    }

    entries = bundle.manifest.get("source_files")

    require(
        isinstance(entries, list)
        and len(entries) == len(expected),
        "Invalid original source manifest.",
    )

    seen = set()

    for entry in entries:

        require(
            isinstance(entry, dict),
            "Invalid source file entry.",
        )

        name = entry.get("filename")

        require(
            isinstance(name, str)
            and name in expected
            and name not in seen,
            "Unexpected or duplicate source filename.",
        )

        seen.add(name)

        path = expected[name]

        require(
            path.is_file(),
            f"Original source missing: {name}",
        )

        checksum = entry.get("sha256")

        require(
            valid_sha256(checksum),
            f"Invalid original source checksum: {name}",
        )

        require(
            file_sha256(path) == checksum,
            f"Original source checksum mismatch: {name}",
        )


def validate_geometry(
    geometry: Any,
    feature_code: str,
) -> None:

    require(
        isinstance(geometry, dict)
        and geometry.get("type") == "MultiPolygon",
        f"Expected MultiPolygon: {feature_code}",
    )

    polygons = geometry.get("coordinates")

    require(
        isinstance(polygons, list)
        and bool(polygons),
        f"Empty geometry: {feature_code}",
    )

    for polygon in polygons:

        require(
            isinstance(polygon, list)
            and bool(polygon),
            f"Empty polygon: {feature_code}",
        )

        for ring in polygon:

            require(
                isinstance(ring, list)
                and len(ring) >= 4,
                f"Invalid polygon ring: {feature_code}",
            )

            require(
                ring[0] == ring[-1],
                f"Unclosed polygon ring: {feature_code}",
            )

            for point in ring:

                require(
                    isinstance(point, list)
                    and len(point) == 2,
                    f"Invalid coordinate: {feature_code}",
                )

                longitude, latitude = point

                require(
                    type(longitude) in (int, float)
                    and type(latitude) in (int, float)
                    and math.isfinite(longitude)
                    and math.isfinite(latitude)
                    and -180 <= longitude <= 180
                    and -90 <= latitude <= 90,
                    f"Coordinate outside WGS84 bounds: "
                    f"{feature_code}",
                )


def validate_feature(
    feature: Any,
    level: int,
) -> dict[str, Any]:

    require(
        isinstance(feature, dict)
        and feature.get("type") == "Feature",
        "Invalid GeoJSON feature.",
    )

    props = feature.get("properties")

    require(
        isinstance(props, dict),
        "Missing feature properties.",
    )

    code = props.get("feature_code")

    require(
        isinstance(code, str)
        and 0 < len(code) <= 150
        and code == code.strip(),
        "Invalid feature code.",
    )

    name = props.get("name")

    require(
        isinstance(name, str)
        and bool(name.strip())
        and len(name) <= 250,
        f"Invalid feature name: {code}",
    )

    require(
        props.get("country_code") == "IN"
        and type(props.get("admin_level")) is int
        and props["admin_level"] == level,
        f"Invalid administrative scope: {code}",
    )

    if level == 0:

        require(
            code == "nwic:derived:IN"
            and props.get("parent_feature_code") is None
            and props.get("feature_role")
            == "derived_administrative_coverage"
            and props.get("is_official_national_boundary")
            is False
            and props.get("quality_status")
            == "validated_candidate",
            "Invalid derived country feature.",
        )

    else:

        source_id = props.get("source_objectid")

        require(
            isinstance(source_id, str)
            and bool(source_id)
            and code == f"nwic:adm{level}:{source_id}",
            f"Invalid provider identifier: {code}",
        )

        source = props.get("source_properties")

        require(
            isinstance(source, dict)
            and str(source.get("objectid")) == source_id,
            f"Source identifier mismatch: {code}",
        )

        state_code = props.get("source_state_code")

        require(
            isinstance(state_code, str)
            and bool(
                re.fullmatch(r"[0-9]{2}", state_code)
            )
            and state_code
            == str(source.get("stcode")).strip().zfill(2),
            f"State code mismatch: {code}",
        )

        require(
            type(props.get("geometry_repaired")) is bool,
            f"Invalid geometry repair flag: {code}",
        )

        district_code = props.get("source_district_code")

        if level == 1:

            require(
                district_code is None,
                f"State contains district code: {code}",
            )

        else:

            require(
                isinstance(district_code, str)
                and bool(district_code)
                and district_code
                == str(source.get("dtcode")).strip(),
                f"District code mismatch: {code}",
            )

        restricted = district_code == "999"

        require(
            props.get("classification_review_required")
            is restricted,
            f"Classification review mismatch: {code}",
        )

        require(
            props.get("lookup_candidate")
            is (not restricted),
            f"Invalid lookup eligibility: {code}",
        )

        expected_status = (
            "classification_review"
            if restricted
            else "validated_candidate"
        )

        require(
            props.get("quality_status")
            == expected_status,
            f"Invalid quality status: {code}",
        )

    validate_geometry(
        feature.get("geometry"),
        code,
    )

    return props


def read_layer(
    bundle: ValidatedBundle,
    level: int,
) -> list[dict[str, Any]]:

    require(
        level in (0, 1, 2),
        "Unsupported administrative level.",
    )

    spec = next(
        layer
        for layer in bundle.layers
        if layer.level == level
    )

    data = read_json(
        bundle.root / spec.filename,
        maximum_bytes=MAX_LAYER_BYTES,
        expected_sha256=spec.sha256,
    )

    require(
        isinstance(data, dict)
        and data.get("type") == "FeatureCollection",
        f"Invalid ADM{level} FeatureCollection.",
    )

    features = data.get("features")

    require(
        isinstance(features, list)
        and len(features) == spec.feature_count,
        f"Feature count mismatch: ADM{level}.",
    )

    codes = set()

    for feature in features:

        props = validate_feature(feature, level)

        code = props["feature_code"]

        require(
            code not in codes,
            f"Duplicate feature code: {code}",
        )

        codes.add(code)

    return features


def load_bundle(root: Path) -> ValidatedBundle:

    bundle = validate_manifest(Path(root))

    verify_original_sources(bundle)

    state_parents = {}

    repaired = {}
    restricted = set()
    district_pairs = set()

    for level in (0, 1, 2):

        features = read_layer(bundle, level)

        for feature in features:

            props = feature["properties"]

            code = props["feature_code"]

            parent = props.get(
                "parent_feature_code"
            )

            if level == 1:

                state_code = props["source_state_code"]

                require(
                    parent == "nwic:derived:IN",
                    f"Invalid country parent: {code}",
                )

                require(
                    state_code not in state_parents,
                    f"Duplicate state code: {state_code}",
                )

                state_parents[state_code] = code

            elif level == 2:

                state_code = props["source_state_code"]

                require(
                    state_code in state_parents
                    and parent == state_parents[state_code],
                    f"Invalid parent state: {code}",
                )

                district_code = props[
                    "source_district_code"
                ]

                if district_code != "999":

                    pair = (
                        state_code,
                        district_code,
                    )

                    require(
                        pair not in district_pairs,
                        f"Duplicate district codes: {pair}",
                    )

                    district_pairs.add(pair)

            if props.get("geometry_repaired"):

                repaired[code] = (
                    level,
                    props["name"],
                )

            if props.get(
                "classification_review_required"
            ):

                restricted.add(code)

        print(
            f"ADM{level}: "
            f"{len(features)} features validated."
        )

        del features

    expected_restricted = bundle.manifest.get(
        "classification_review_features"
    )

    require(
        isinstance(expected_restricted, list)
        and all(
            isinstance(code, str)
            for code in expected_restricted
        )
        and len(expected_restricted)
        == len(restricted)
        and set(expected_restricted) == restricted,
        "Classification review manifest mismatch.",
    )

    report = read_json(
        bundle.root / "geometry_repairs.json"
    )

    require(
        isinstance(report, list)
        and len(report) == len(repaired)
        and bundle.manifest.get("geometry_repairs")
        == len(repaired),
        "Geometry repair count mismatch.",
    )

    reported_codes = set()

    for entry in report:

        require(
            isinstance(entry, dict),
            "Invalid repair report entry.",
        )

        code = entry.get("feature_code")

        require(
            isinstance(code, str)
            and code in repaired
            and code not in reported_codes,
            "Invalid or duplicate repair entry.",
        )

        require(
            repaired[code]
            == (entry.get("admin_level"), entry.get("name"))
            and entry.get("method") == "ST_MakeValid",
            f"Repair provenance mismatch: {code}",
        )

        change = entry.get("area_change_percent")

        require(
            type(change) in (int, float)
            and math.isfinite(change)
            and 0 <= change <= 0.1,
            f"Repair tolerance exceeded: {code}",
        )

        reported_codes.add(code)

    require(
        reported_codes == set(repaired),
        "Incomplete geometry repair report.",
    )

    print("\nGeometry repairs:", len(repaired))
    print("Classification reviews:", len(restricted))

    print(
        "Total validated features:",
        sum(
            layer.feature_count
            for layer in bundle.layers
        ),
    )

    return bundle


def main() -> int:

    parser = argparse.ArgumentParser(
        description="Validate administrative dataset bundle."
    )

    parser.add_argument(
        "--bundle",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    try:

        load_bundle(args.bundle)

    except (DatasetValidationError, OSError) as error:

        print(f"\nValidation failed: {error}")

        return 1

    print("\nBundle validation completed successfully.")
    print("No database changes were made.")

    return 0


if __name__ == "__main__":

    raise SystemExit(main())