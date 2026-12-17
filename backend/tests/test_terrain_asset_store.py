from hashlib import sha256

import pytest

from app.services.terrain.copernicus_dem_adapter import (
    DEM_ENDPOINT,
    TerrainTile,
    TerrainAcquisitionError,
    tile_name,
)

from app.services.terrain.terrain_asset_store import (
    TerrainTileStore,
)


def make_tile(tmp_path):

    tile_id = tile_name(10, 77)

    content = b"synthetic-dem-test-payload"

    path = tmp_path / "original.tif"

    path.write_bytes(content)

    return TerrainTile(
        tile_id=tile_id,
        url=f"{DEM_ENDPOINT}/{tile_id}/{tile_id}.tif",
        path=path,
        checksum=sha256(content).hexdigest(),
        size_bytes=len(content),
    )


def test_original_tile_storage(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    tile = make_tile(tmp_path)

    result = store.save(tile)

    assert result.checksum == tile.checksum

    assert result.path.read_bytes() == tile.path.read_bytes()


def test_verified_cache_reuse(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    tile = make_tile(tmp_path)

    first = store.save(tile)

    second = store.save(tile)

    cached = store.find(tile.tile_id)

    assert first.path == second.path

    assert second.path == cached.path

    assert len(
        list(
            (tmp_path / "assets").rglob("*.tif")
        )
    ) == 1


def test_corrupt_cached_tile_rejected(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    tile = store.save(
        make_tile(tmp_path)
    )

    tile.path.write_bytes(
        b"corrupted"
    )

    with pytest.raises(
        TerrainAcquisitionError,
        match="integrity",
    ):

        store.find(tile.tile_id)


def test_invalid_original_checksum_rejected(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    tile = make_tile(tmp_path)

    tile.path.write_bytes(
        b"incorrect payload"
    )

    with pytest.raises(
        TerrainAcquisitionError,
        match="integrity",
    ):

        store.save(tile)


def test_tile_reference_is_relative(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    metadata = store.manifest_entry(
        make_tile(tmp_path)
    )

    assert metadata["asset_reference"].startswith(
        "tiles/"
    )

    assert metadata["asset_reference"].endswith(
        ".tif"
    )


def test_missing_cache_returns_none(tmp_path):

    store = TerrainTileStore(
        tmp_path / "assets"
    )

    assert store.find(
        tile_name(10, 77)
    ) is None
