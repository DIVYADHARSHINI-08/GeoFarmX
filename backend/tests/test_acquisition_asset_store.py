import hashlib

import pytest

from pydantic import BaseModel

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)


class SampleBatch(BaseModel):

    value: float
    unit: str


def test_asset_checksum(tmp_path):

    store = AcquisitionAssetStore(tmp_path)

    result = store.save(
        SampleBatch(
            value=25.0,
            unit="degC",
        )
    )

    path = tmp_path / result.reference

    assert path.exists()

    assert hashlib.sha256(
        path.read_bytes()
    ).hexdigest() == result.sha256


def test_identical_asset_reused(tmp_path):

    store = AcquisitionAssetStore(tmp_path)

    batch = SampleBatch(
        value=25.0,
        unit="degC",
    )

    first = store.save(batch)
    second = store.save(batch)

    assert first.reference == second.reference
    assert first.sha256 == second.sha256

    assert len(list(tmp_path.rglob("*.json"))) == 1


def test_modified_asset_rejected(tmp_path):

    store = AcquisitionAssetStore(tmp_path)

    batch = SampleBatch(
        value=25.0,
        unit="degC",
    )

    result = store.save(batch)

    path = tmp_path / result.reference

    path.write_text(
        "modified content",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError):

        store.save(batch)
