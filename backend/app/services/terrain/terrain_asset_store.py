"""
Content-addressed storage for original Copernicus DEM tiles.
"""

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import json
import os
import re
import shutil
import tempfile

import rasterio

from app.services.terrain.copernicus_dem_adapter import (
    CopernicusDEMAdapter,
    TerrainAcquisitionError,
    TerrainTile,
    DEM_ENDPOINT,
    MAX_TILE_BYTES,
)


CACHE_VERSION = "copernicus_glo30_aws_2021"


def file_checksum(path):

    digest = sha256()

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


class TerrainTileStore:

    def __init__(self, root):

        self.root = Path(root).resolve()

        self.directory = (
            self.root
            / "tiles"
            / CACHE_VERSION
        )

    def _index_path(self, tile_id):

        if not re.fullmatch(
            r"Copernicus_DSM_COG_10_[NS]\d{2}_00_[EW]\d{3}_00_DEM",
            tile_id,
        ):

            raise TerrainAcquisitionError(
                "Invalid DEM tile identifier."
            )

        return (
            self.directory
            / "index"
            / f"{tile_id}.json"
        )

    def _asset_path(self, checksum):

        if not re.fullmatch(
            r"[0-9a-f]{64}",
            checksum,
        ):

            raise TerrainAcquisitionError(
                "Invalid DEM checksum."
            )

        return (
            self.directory
            / "sha256"
            / f"{checksum}.tif"
        )

    def find(self, tile_id):

        index = self._index_path(
            tile_id
        )

        if not index.exists():

            return None

        metadata = json.loads(
            index.read_bytes()
        )

        expected_url = (
            f"{DEM_ENDPOINT}/{tile_id}/{tile_id}.tif"
        )

        if (
            metadata["tile_id"] != tile_id
            or metadata["url"] != expected_url
        ):

            raise TerrainAcquisitionError(
                "Cached DEM metadata mismatch."
            )

        path = self._asset_path(
            metadata["sha256"]
        )

        if (
            not path.is_file()
            or path.stat().st_size != metadata["size_bytes"]
            or path.stat().st_size > MAX_TILE_BYTES
            or file_checksum(path) != metadata["sha256"]
        ):

            raise TerrainAcquisitionError(
                "Cached DEM tile failed integrity verification."
            )

        return TerrainTile(
            tile_id=tile_id,
            url=metadata["url"],
            path=path,
            checksum=metadata["sha256"],
            size_bytes=metadata["size_bytes"],
        )

    def save(self, tile):

        expected_url = (
            f"{DEM_ENDPOINT}/{tile.tile_id}/{tile.tile_id}.tif"
        )

        if (
            tile.url != expected_url
            or not tile.path.is_file()
            or tile.size_bytes <= 0
            or tile.size_bytes > MAX_TILE_BYTES
            or tile.path.stat().st_size != tile.size_bytes
            or file_checksum(tile.path) != tile.checksum
        ):

            raise TerrainAcquisitionError(
                "Original DEM tile integrity verification failed."
            )

        existing = self.find(
            tile.tile_id
        )

        if existing is not None:

            if existing.checksum != tile.checksum:

                raise TerrainAcquisitionError(
                    "DEM tile version conflict. "
                    "Explicit cache refresh required."
                )

            return existing

        destination = self._asset_path(
            tile.checksum
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if destination.exists():

            if (
                destination.stat().st_size != tile.size_bytes
                or file_checksum(destination) != tile.checksum
            ):

                raise TerrainAcquisitionError(
                    "Existing binary DEM asset is corrupted."
                )

        else:

            temporary = None

            try:

                with tempfile.NamedTemporaryFile(
                    dir=destination.parent,
                    delete=False,
                ) as stream:

                    temporary = Path(
                        stream.name
                    )

                    with tile.path.open("rb") as source:

                        shutil.copyfileobj(
                            source,
                            stream,
                        )

                    stream.flush()

                    os.fsync(
                        stream.fileno()
                    )

                if file_checksum(temporary) != tile.checksum:

                    raise TerrainAcquisitionError(
                        "DEM copy checksum mismatch."
                    )

                os.replace(
                    temporary,
                    destination,
                )

            finally:

                if temporary is not None:

                    temporary.unlink(
                        missing_ok=True
                    )

        metadata = {
            "tile_id": tile.tile_id,
            "url": tile.url,
            "sha256": tile.checksum,
            "size_bytes": tile.size_bytes,
            "stored_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        atomic_write(
            self._index_path(tile.tile_id),
            json.dumps(
                metadata,
                sort_keys=True,
            ).encode("utf-8"),
        )

        return self.find(
            tile.tile_id
        )

    def manifest_entry(self, tile):

        stored = self.save(tile)

        metadata = json.loads(
            self._index_path(
                stored.tile_id
            ).read_bytes()
        )

        return {
            **metadata,
            "asset_reference": stored.path.relative_to(
                self.root
            ).as_posix(),
        }


class CachedCopernicusDEMAdapter(
    CopernicusDEMAdapter
):

    def __init__(
        self,
        client,
        store,
    ):

        super().__init__(
            client
        )

        self.store = store

    def _download_tile(
        self,
        tile_id,
        directory,
    ):

        cached = self.store.find(
            tile_id
        )

        if cached is not None:

            return cached

        tile = super()._download_tile(
            tile_id,
            directory,
        )

        with rasterio.open(tile.path) as dataset:

            self._validate_dataset(
                dataset
            )

        return self.store.save(
            tile
        )
