"""
GeoFarmX content-addressed satellite raster window storage.

Preserves native digital numbers, masks, georeferencing
and derived NDVI without downloading full satellite assets.
"""

import hashlib
import io
import json
import os
import re
import tempfile

from pathlib import Path

import numpy as np


STORAGE_VERSION = "satellite_raster_windows_v1"

REQUIRED_SOURCE_WINDOWS = (
    "red",
    "nir",
    "scl",
)


class SatelliteAssetError(RuntimeError):
    """Satellite storage or integrity verification failure."""


def file_checksum(path):

    digest = hashlib.sha256()

    with Path(path).open("rb") as stream:

        while chunk := stream.read(1024 * 1024):

            digest.update(chunk)

    return digest.hexdigest()


def atomic_write(path, content):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = None

    try:

        with tempfile.NamedTemporaryFile(
            dir=path.parent,
            delete=False,
        ) as stream:

            temporary = Path(stream.name)

            stream.write(content)

            stream.flush()

            os.fsync(stream.fileno())

        os.replace(
            temporary,
            path,
        )

    finally:

        if temporary is not None:

            temporary.unlink(
                missing_ok=True
            )


class SatelliteAssetStore:

    def __init__(self, root):

        self.root = Path(root).resolve()

        self.directory = (
            self.root
            / "satellite"
            / STORAGE_VERSION
            / "sha256"
        )

    def _asset_path(self, checksum):

        if not isinstance(checksum, str):

            raise SatelliteAssetError(
                "Invalid asset checksum."
            )

        if not re.fullmatch(
            r"[0-9a-f]{64}",
            checksum,
        ):

            raise SatelliteAssetError(
                "Invalid asset checksum."
            )

        return self.directory / f"{checksum}.npy"

    def _validate_array(self, array):

        array = np.asarray(array)

        if array.ndim != 2:

            raise SatelliteAssetError(
                "Satellite arrays must be two-dimensional."
            )

        if array.size == 0:

            raise SatelliteAssetError(
                "Empty raster arrays cannot be stored."
            )

        if array.dtype.kind not in "buif":

            raise SatelliteAssetError(
                "Unsupported raster data type."
            )

        return array

    def save_array(self, array):

        array = self._validate_array(array)

        array = np.ascontiguousarray(array)

        buffer = io.BytesIO()

        np.save(
            buffer,
            array,
            allow_pickle=False,
        )

        content = buffer.getvalue()

        checksum = hashlib.sha256(
            content
        ).hexdigest()

        destination = self._asset_path(
            checksum
        )

        if destination.exists():

            if (
                not destination.is_file()
                or destination.stat().st_size != len(content)
                or file_checksum(destination) != checksum
            ):

                raise SatelliteAssetError(
                    "Existing satellite asset is corrupted."
                )

        else:

            atomic_write(
                destination,
                content,
            )

        reference = {
            "asset_reference": destination.relative_to(
                self.root
            ).as_posix(),
            "sha256": checksum,
            "size_bytes": len(content),
            "shape": list(array.shape),
            "dtype": array.dtype.str,
            "format": "npy",
        }

        self.verify_array(
            reference
        )

        return reference

    def verify_array(self, reference):

        path = self._asset_path(
            reference["sha256"]
        )

        if path.relative_to(
            self.root
        ).as_posix() != reference["asset_reference"]:

            raise SatelliteAssetError(
                "Satellite asset reference mismatch."
            )

        if not path.is_file():

            raise SatelliteAssetError(
                "Satellite asset is missing."
            )

        if path.stat().st_size != reference["size_bytes"]:

            raise SatelliteAssetError(
                "Satellite asset size mismatch."
            )

        if file_checksum(path) != reference["sha256"]:

            raise SatelliteAssetError(
                "Satellite asset checksum mismatch."
            )

        return path

    def load_array(self, reference):

        path = self.verify_array(
            reference
        )

        try:

            with path.open("rb") as stream:

                array = np.load(
                    stream,
                    allow_pickle=False,
                )

        except (ValueError, OSError, EOFError) as exc:

            raise SatelliteAssetError(
                "Unable to decode satellite array."
            ) from exc

        array = self._validate_array(array)

        if (
            list(array.shape) != reference["shape"]
            or array.dtype.str != reference["dtype"]
        ):

            raise SatelliteAssetError(
                "Satellite array metadata mismatch."
            )

        return array

    def save_masked_array(self, array):

        masked = np.ma.asarray(array)

        return {
            "data": self.save_array(
                np.ma.getdata(masked)
            ),
            "mask": self.save_array(
                np.ma.getmaskarray(masked)
            ),
            "mask_convention": "true_means_missing",
        }

    def load_masked_array(self, reference):

        data = self.load_array(
            reference["data"]
        )

        mask = self.load_array(
            reference["mask"]
        )

        if (
            mask.dtype != np.dtype(bool)
            or mask.shape != data.shape
        ):

            raise SatelliteAssetError(
                "Invalid stored raster mask."
            )

        return np.ma.array(
            data,
            mask=mask,
        )

    def _grid_metadata(self, crs, transform):

        if crs is None:

            raise SatelliteAssetError(
                "Raster CRS is missing."
            )

        coefficients = [
            float(value)
            for value in tuple(transform)[:6]
        ]

        if (
            len(coefficients) != 6
            or not np.isfinite(coefficients).all()
        ):

            raise SatelliteAssetError(
                "Invalid raster affine transform."
            )

        a, b, _, d, e, _ = coefficients

        if a * e - b * d == 0:

            raise SatelliteAssetError(
                "Degenerate raster affine transform."
            )

        return {
            "crs": str(crs),
            "affine_transform": coefficients,
        }

    def _validate_source_window(self, window):

        data = self._validate_array(
            np.ma.getdata(window["data"])
        )

        grid = self._grid_metadata(
            window["crs"],
            window["transform"],
        )

        native_window = window["window"]

        required_keys = (
            "column_offset",
            "row_offset",
            "width",
            "height",
        )

        normalized_window = {}

        for key in required_keys:

            value = native_window[key]

            if (
                isinstance(value, bool)
                or not isinstance(
                    value,
                    (int, np.integer),
                )
                or value < 0
            ):

                raise SatelliteAssetError(
                    f"Invalid native window: {key}."
                )

            normalized_window[key] = int(value)

        if data.shape != (
            normalized_window["height"],
            normalized_window["width"],
        ):

            raise SatelliteAssetError(
                "Native window dimensions do not match raster data."
            )

        return {
            **grid,
            "native_window": normalized_window,
        }

    def save_result(self, result):

        analysis = result["analysis"]

        provenance = result["provenance"]

        source_windows = result["source_windows"]

        if provenance.get(
            "full_original_asset_downloaded"
        ) is not False:

            raise SatelliteAssetError(
                "Expected extracted raster windows, not full assets."
            )

        if provenance.get(
            "source_support"
        ) != "native_raster_windows":

            raise SatelliteAssetError(
                "Unexpected satellite source support."
            )

        if set(source_windows) != set(
            REQUIRED_SOURCE_WINDOWS
        ):

            raise SatelliteAssetError(
                "Required satellite source windows are missing."
            )

        if not isinstance(
            analysis.get("publishable"),
            bool,
        ):

            raise SatelliteAssetError(
                "Missing satellite publication status."
            )

        publishable = analysis["publishable"]

        if publishable != (
            analysis.get("status") == "succeeded"
        ):

            raise SatelliteAssetError(
                "Inconsistent satellite publication status."
            )

        field_mask = self._validate_array(
            result["field_mask"]
        )

        if field_mask.dtype != np.dtype(bool):

            raise SatelliteAssetError(
                "Field mask must contain boolean values."
            )

        ndvi = self._validate_array(
            result["ndvi"]
        )

        aligned_scl = np.ma.asarray(
            result["aligned_scl"]
        )

        if (
            ndvi.shape != field_mask.shape
            or aligned_scl.shape != field_mask.shape
        ):

            raise SatelliteAssetError(
                "Derived raster grid mismatch."
            )

        if ndvi.dtype.kind != "f":

            raise SatelliteAssetError(
                "NDVI raster must contain floating-point values."
            )

        if int(field_mask.sum()) != analysis[
            "selected_pixel_count"
        ]:

            raise SatelliteAssetError(
                "Field mask pixel count mismatch."
            )

        if publishable:

            valid = np.isfinite(ndvi)

            if np.isinf(ndvi).any():

                raise SatelliteAssetError(
                    "NDVI contains infinite values."
                )

            if int(valid.sum()) != analysis[
                "valid_pixel_count"
            ]:

                raise SatelliteAssetError(
                    "NDVI valid pixel count mismatch."
                )

            if np.any(valid & ~field_mask):

                raise SatelliteAssetError(
                    "NDVI contains pixels outside the field."
                )

            if np.any(
                (ndvi[valid] < -1)
                | (ndvi[valid] > 1)
            ):

                raise SatelliteAssetError(
                    "NDVI values exceed the valid range."
                )

        grid = self._grid_metadata(
            result["crs"],
            result["transform"],
        )

        # Validate metadata before writing binary assets.
        json.dumps(
            {
                "analysis": analysis,
                "provenance": provenance,
                "scene": result["scene"],
            },
            allow_nan=False,
            sort_keys=True,
        )

        source_metadata = {}

        for name in REQUIRED_SOURCE_WINDOWS:

            source_metadata[name] = (
                self._validate_source_window(
                    source_windows[name]
                )
            )

        for name in ("red", "nir"):

            window = source_windows[name]

            if np.ma.asarray(
                window["data"]
            ).shape != field_mask.shape:

                raise SatelliteAssetError(
                    f"{name} raster does not match the derived grid."
                )

            if (
                source_metadata[name]["crs"] != grid["crs"]
                or source_metadata[name]["affine_transform"]
                != grid["affine_transform"]
            ):

                raise SatelliteAssetError(
                    f"{name} raster georeferencing mismatch."
                )

        stored_windows = {}

        for name in REQUIRED_SOURCE_WINDOWS:

            window = source_windows[name]

            stored_windows[name] = {
                **source_metadata[name],
                "raster": self.save_masked_array(
                    window["data"]
                ),
            }

        manifest = {
            "storage_version": STORAGE_VERSION,
            "asset_type": "extracted_satellite_raster_windows",
            "full_original_asset_downloaded": False,
            "analysis": analysis,
            "provenance": provenance,
            "scene": result["scene"],
            "derived_grid": {
                **grid,
                "shape": list(field_mask.shape),
            },
            "source_windows": stored_windows,
            "field_mask": self.save_array(
                field_mask
            ),
            "aligned_scl": self.save_masked_array(
                aligned_scl
            ),
            "ndvi": (
                self.save_array(ndvi)
                if publishable
                else None
            ),
            "ndvi_publishable": publishable,
        }

        json.dumps(
            manifest,
            allow_nan=False,
            sort_keys=True,
        )

        self.verify_manifest(
            manifest
        )

        return manifest

    def verify_manifest(self, manifest):

        if manifest.get(
            "storage_version"
        ) != STORAGE_VERSION:

            raise SatelliteAssetError(
                "Unsupported satellite storage version."
            )

        for name in REQUIRED_SOURCE_WINDOWS:

            window = manifest["source_windows"][name]

            self.load_masked_array(
                window["raster"]
            )

        field_mask = self.load_array(
            manifest["field_mask"]
        )

        if field_mask.dtype != np.dtype(bool):

            raise SatelliteAssetError(
                "Stored field mask is not boolean."
            )

        aligned_scl = self.load_masked_array(
            manifest["aligned_scl"]
        )

        if aligned_scl.shape != field_mask.shape:

            raise SatelliteAssetError(
                "Stored classification grid mismatch."
            )

        if manifest["ndvi_publishable"]:

            if manifest["ndvi"] is None:

                raise SatelliteAssetError(
                    "Publishable NDVI asset is missing."
                )

            ndvi = self.load_array(
                manifest["ndvi"]
            )

            if ndvi.shape != field_mask.shape:

                raise SatelliteAssetError(
                    "Stored NDVI grid mismatch."
                )

        elif manifest["ndvi"] is not None:

            raise SatelliteAssetError(
                "Nonpublishable NDVI must not be exposed."
            )

        return True
