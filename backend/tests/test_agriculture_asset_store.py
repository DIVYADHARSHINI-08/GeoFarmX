import hashlib

from copy import deepcopy
from uuid import uuid4

import pytest

from app.services.agriculture.gaez_adapter import (
    BUCKET,
    build_asset_name,
)

from app.services.agriculture.gaez_processing import (
    analyze_gaez_cells,
)

from app.services.agriculture.agriculture_asset_store import (
    AgricultureAssetError,
    AgricultureAssetStore,
    build_manifest,
)


@pytest.fixture
def acquisition():

    cells = [
        {
            "native_row": 9539,
            "native_column": 30899,
            "class_raw": 5,
            "continuous_index_raw": 2833,
            "intersection_m2": 50.0,
        },
        {
            "native_row": 9540,
            "native_column": 30899,
            "class_raw": 4,
            "continuous_index_raw": 4389,
            "intersection_m2": 50.0,
        },
    ]

    assets = {}

    for indicator in (
        "class_index",
        "continuous_index",
    ):

        name = build_asset_name(
            indicator,
            "ALF",
            "HP0120",
            "LRLM",
        )

        assets[indicator] = {
            "object_name": name,
            "url": (
                "https://storage.googleapis.com/"
                + BUCKET
                + "/"
                + name
            ),
            "generation": "123",
            "size_bytes": 1000,
            "crc32c": "AAAAAA==",
            "md5_hash": None,
        }

    return {
        "cells": cells,
        "analysis": analyze_gaez_cells(cells, 100),
        "provenance": {
            "source_code": "fao_gaez_v5",
            "dataset_version": "GAEZ v5",
            "crop_code": "ALF",
            "reference_period": "2001-2020",
            "management": "rainfed_low_input",
            "source_generation_pinned": True,
            "full_source_checksum_verified": False,
            "assets": assets,
        },
    }


def test_manifest_creation(acquisition):

    boundary = uuid4()

    manifest = build_manifest(
        acquisition,
        boundary,
    )

    assert manifest["field_boundary_id"] == str(boundary)
    assert manifest["acquisition"] == acquisition


def test_asset_save_and_load(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    boundary = uuid4()

    stored = store.save(acquisition, boundary)

    loaded = store.load(stored["asset_reference"])

    assert stored["created"] is True
    assert loaded["acquisition"] == acquisition
    assert loaded["field_boundary_id"] == str(boundary)


def test_sha256_integrity(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    stored = store.save(acquisition, uuid4())

    path = tmp_path / stored["asset_reference"]

    raw = path.read_bytes()

    assert hashlib.sha256(raw).hexdigest() == (
        stored["payload_sha256"]
    )


def test_duplicate_asset_reused(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    boundary = uuid4()

    first = store.save(acquisition, boundary)
    second = store.save(acquisition, boundary)

    assert first["asset_reference"] == second["asset_reference"]
    assert second["created"] is False

    assert len(list(tmp_path.rglob("*.json"))) == 1


def test_boundary_identity_preserved(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    first = store.save(acquisition, uuid4())
    second = store.save(acquisition, uuid4())

    assert first["asset_reference"] != second["asset_reference"]


def test_corruption_detected(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    saved = store.save(acquisition, uuid4())

    path = tmp_path / saved["asset_reference"]

    path.write_bytes(b"corrupted")

    with pytest.raises(AgricultureAssetError):

        store.load(saved["asset_reference"])


def test_corrupted_asset_not_overwritten(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    boundary = uuid4()

    saved = store.save(acquisition, boundary)

    path = tmp_path / saved["asset_reference"]

    path.write_bytes(b"corrupted")

    with pytest.raises(AgricultureAssetError):

        store.save(acquisition, boundary)

    assert path.read_bytes() == b"corrupted"


@pytest.mark.parametrize(
    "reference",
    [
        "../example.json",
        "sha256/../../example.json",
        "example.json",
        "sha256/invalid.json",
    ],
)
def test_invalid_asset_reference(tmp_path, reference):

    store = AgricultureAssetStore(tmp_path)

    with pytest.raises(AgricultureAssetError):

        store.load(reference)


def test_invalid_boundary_identifier(acquisition):

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, "invalid")


def test_unpinned_source_rejected(acquisition):

    acquisition["provenance"]["source_generation_pinned"] = False

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, uuid4())


def test_false_full_checksum_claim_rejected(acquisition):

    acquisition["provenance"][
        "full_source_checksum_verified"
    ] = True

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, uuid4())


def test_analysis_tampering_rejected(acquisition):

    acquisition["analysis"]["summary"][
        "weighted_index_native"
    ] = 9999

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, uuid4())


def test_source_mismatch_rejected(acquisition):

    acquisition["provenance"]["assets"][
        "class_index"
    ]["object_name"] = "wrong-object.tif"

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, uuid4())


def test_invalid_provider_checksum(acquisition):

    acquisition["provenance"]["assets"][
        "class_index"
    ]["crc32c"] = "invalid"

    with pytest.raises(AgricultureAssetError):

        build_manifest(acquisition, uuid4())


def test_failed_suitability_evidence_preserved(
    tmp_path,
    acquisition,
):

    result = deepcopy(acquisition)

    result["cells"][0]["continuous_index_raw"] = -9
    result["cells"][1]["continuous_index_raw"] = -9

    result["analysis"] = analyze_gaez_cells(
        result["cells"],
        100,
    )

    store = AgricultureAssetStore(tmp_path)

    saved = store.save(result, uuid4())

    loaded = store.load(saved["asset_reference"])

    assert loaded["acquisition"]["analysis"]["status"] == (
        "no_data"
    )

    assert loaded["acquisition"]["analysis"]["summary"] is None


def test_temporary_files_removed(tmp_path, acquisition):

    store = AgricultureAssetStore(tmp_path)

    store.save(acquisition, uuid4())

    assert not list(tmp_path.rglob("*.tmp"))
