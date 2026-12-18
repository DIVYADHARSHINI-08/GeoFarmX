"""Content-addressed storage for GAEZ agricultural acquisitions."""

import base64
import hashlib
import json
import os
import re
import tempfile

from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from .gaez_adapter import (
    BUCKET,
    PERIODS,
    MANAGEMENT,
    build_asset_name,
    generation_pinned_url,
)

from .gaez_processing import analyze_gaez_cells


SCHEMA_VERSION = "gaez_acquisition_manifest_v1"

MAX_MANIFEST_BYTES = 8 * 1024 * 1024


class AgricultureAssetError(ValueError):
    """Invalid agricultural acquisition asset."""


def canonical_bytes(payload):

    try:

        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

    except (TypeError, ValueError) as error:

        raise AgricultureAssetError(
            "Manifest is not valid JSON."
        ) from error

    if len(encoded) > MAX_MANIFEST_BYTES:
        raise AgricultureAssetError("Manifest exceeds size limit.")

    return encoded


def validate_provenance(provenance):

    if provenance.get("source_code") != "fao_gaez_v5":
        raise AgricultureAssetError("Unexpected source.")

    if provenance.get("dataset_version") != "GAEZ v5":
        raise AgricultureAssetError("Unexpected dataset version.")

    if provenance.get("source_generation_pinned") is not True:
        raise AgricultureAssetError("Unpinned source generation.")

    if provenance.get("full_source_checksum_verified") is not False:
        raise AgricultureAssetError(
            "Unexpected full source checksum verification state."
        )

    period = next(
        (
            key for key, value in PERIODS.items()
            if value == provenance.get("reference_period")
        ),
        None,
    )

    management = next(
        (
            key for key, value in MANAGEMENT.items()
            if value == provenance.get("management")
        ),
        None,
    )

    assets = provenance.get("assets", {})

    if set(assets) != {"class_index", "continuous_index"}:
        raise AgricultureAssetError("Incomplete raster asset pair.")

    for indicator, asset in assets.items():

        expected_name = build_asset_name(
            indicator,
            provenance.get("crop_code"),
            period,
            management,
        )

        expected_url = (
            "https://storage.googleapis.com/"
            + BUCKET
            + "/"
            + quote(expected_name, safe="/")
        )

        if asset.get("object_name") != expected_name:
            raise AgricultureAssetError("Source object mismatch.")

        if asset.get("url") != expected_url:
            raise AgricultureAssetError("Source URL mismatch.")

        generation_pinned_url(asset)

        size = asset.get("size_bytes")

        if (
            isinstance(size, bool)
            or not isinstance(size, int)
            or size <= 0
        ):
            raise AgricultureAssetError("Invalid source size.")

        try:

            checksum = base64.b64decode(
                asset["crc32c"],
                validate=True,
            )

        except (KeyError, TypeError, ValueError) as error:

            raise AgricultureAssetError(
                "Invalid provider CRC32C metadata."
            ) from error

        if len(checksum) != 4:
            raise AgricultureAssetError("Invalid CRC32C length.")


def build_manifest(result, field_boundary_id):

    try:

        boundary_id = str(UUID(str(field_boundary_id)))

    except (TypeError, ValueError) as error:

        raise AgricultureAssetError(
            "Invalid field boundary identifier."
        ) from error

    if not isinstance(result, dict):
        raise AgricultureAssetError("Invalid acquisition payload.")

    if set(result) != {"cells", "analysis", "provenance"}:
        raise AgricultureAssetError("Incomplete acquisition payload.")

    cells = result["cells"]
    analysis = result["analysis"]
    provenance = result["provenance"]

    if not isinstance(cells, list) or len(cells) > 4096:
        raise AgricultureAssetError("Invalid native cell collection.")

    validate_provenance(provenance)

    recalculated = analyze_gaez_cells(
        cells,
        analysis["field_area_m2"],
        analysis["minimum_valid_fraction"],
    )

    if recalculated != analysis:
        raise AgricultureAssetError(
            "Stored analysis does not match native cell evidence."
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "field_boundary_id": boundary_id,
        "acquisition": result,
    }


class AgricultureAssetStore:

    def __init__(self, root):

        self.root = Path(root).resolve()

    def _resolve_reference(self, reference):

        if not isinstance(reference, str) or not re.fullmatch(
            r"sha256/[a-f0-9]{64}\.json",
            reference,
        ):
            raise AgricultureAssetError("Invalid asset reference.")

        directory = self.root / "sha256"

        if directory.is_symlink():
            raise AgricultureAssetError("Unsafe asset directory.")

        path = self.root / reference

        if path.is_symlink():
            raise AgricultureAssetError("Unsafe asset file.")

        return path

    def _read_verified(self, reference):

        path = self._resolve_reference(reference)

        expected_hash = path.stem

        with path.open("rb") as stream:

            raw = stream.read(MAX_MANIFEST_BYTES + 1)

        if len(raw) > MAX_MANIFEST_BYTES:
            raise AgricultureAssetError("Stored asset too large.")

        actual_hash = hashlib.sha256(raw).hexdigest()

        if actual_hash != expected_hash:
            raise AgricultureAssetError("Asset SHA256 mismatch.")

        return raw

    def save(self, result, field_boundary_id):

        manifest = build_manifest(
            result,
            field_boundary_id,
        )

        raw = canonical_bytes(manifest)

        digest = hashlib.sha256(raw).hexdigest()

        reference = f"sha256/{digest}.json"

        destination = self._resolve_reference(reference)

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if destination.exists():

            if self._read_verified(reference) != raw:
                raise AgricultureAssetError("Existing asset mismatch.")

            created = False

        else:

            descriptor, temporary_name = tempfile.mkstemp(
                suffix=".tmp",
                dir=destination.parent,
            )

            temporary = Path(temporary_name)

            try:

                with os.fdopen(descriptor, "wb") as stream:

                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())

                try:

                    os.link(temporary, destination)

                    created = True

                except FileExistsError:

                    if self._read_verified(reference) != raw:
                        raise AgricultureAssetError(
                            "Concurrent asset mismatch."
                        )

                    created = False

            finally:

                temporary.unlink(missing_ok=True)

        self._read_verified(reference)

        return {
            "asset_reference": reference,
            "payload_sha256": digest,
            "size_bytes": len(raw),
            "created": created,
        }

    def load(self, reference):

        raw = self._read_verified(reference)

        try:

            manifest = json.loads(raw)

        except (UnicodeDecodeError, ValueError) as error:

            raise AgricultureAssetError(
                "Invalid stored manifest."
            ) from error

        if manifest.get("schema_version") != SCHEMA_VERSION:
            raise AgricultureAssetError("Unsupported manifest version.")

        verified = build_manifest(
            manifest["acquisition"],
            manifest["field_boundary_id"],
        )

        if canonical_bytes(verified) != raw:
            raise AgricultureAssetError("Manifest consistency failure.")

        return verified
