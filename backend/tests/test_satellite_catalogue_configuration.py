from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.mapping import (
    map_source_metadata,
    map_source_variables,
)


def sentinel_source():

    return next(
        source
        for source in build_catalogue()
        if source.source_code == "sentinel2_l2a"
    )


def test_collection_one_configuration():

    source = sentinel_source()

    assert source.dataset_version == "sentinel-2-c1-l2a"

    assert str(source.access_url).rstrip("/") == (
        "https://earth-search.aws.element84.com/v1"
    )


def test_sentinel_bands_preserved():

    variables = {
        item["code"]: item
        for item in map_source_variables(
            sentinel_source()
        )
    }

    assert variables["b04"]["evidence_type"] == (
        "satellite_estimate"
    )

    assert variables["b08"]["evidence_type"] == (
        "satellite_estimate"
    )


def test_ndvi_derived_indicator():

    variables = {
        item["code"]: item
        for item in map_source_variables(
            sentinel_source()
        )
    }

    assert variables["ndvi"]["evidence_type"] == (
        "derived_indicator"
    )

    assert variables["ndvi"]["native_unit"] == "1"

    assert variables["ndvi"]["canonical_unit"] == "1"


def test_catalogue_does_not_automatically_activate():

    source = map_source_metadata(
        sentinel_source()
    )

    assert source["is_enabled"] is False

    assert source["access_status"] == "unknown"

    assert source["license_status"] == "unknown"


def test_existing_metadata_inherits_source_evidence():

    sources = build_catalogue()

    for source in sources:

        if source.source_code == "sentinel2_l2a":
            continue

        mapped = map_source_variables(source)

        assert len(mapped) == len(source.variables)

        for variable in source.variables:

            if variable.evidence_type is None:

                row = next(
                    item
                    for item in mapped
                    if item["code"] == variable.code
                )

                expected = {
                    "user_provided": "user_reported",
                    "published_reference": "reference_knowledge",
                }.get(
                    source.evidence_type.value,
                    source.evidence_type.value,
                )

                assert row["evidence_type"] == expected
