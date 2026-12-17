import copy

import httpx
import pytest

from app.services.satellite.sentinel2_adapter import (
    Sentinel2Adapter,
    Sentinel2Error,
    COLLECTION,
    trusted_asset_url,
    validate_geometry,
    validate_date_range,
    get_encoding,
)


GEOMETRY = {
    "type": "Polygon",
    "coordinates": [[
        [77.495, 10.495],
        [77.505, 10.495],
        [77.505, 10.505],
        [77.495, 10.505],
        [77.495, 10.495],
    ]],
}


BUCKET = (
    "https://e84-earth-search-sentinel-data."
    "s3.us-west-2.amazonaws.com"
)


def make_scene(
    scene_id="test-scene",
    cloud=5,
    timestamp="2025-02-21T05:26:25Z",
):

    band = {
        "scale": 0.0001,
        "offset": -0.1,
        "nodata": 0,
    }

    return {
        "id": scene_id,
        "collection": COLLECTION,
        "geometry": copy.deepcopy(GEOMETRY),
        "properties": {
            "datetime": timestamp,
            "eo:cloud_cover": cloud,
        },
        "assets": {
            "red": {
                "href": f"{BUCKET}/test/B04.tif",
                "raster:bands": [dict(band)],
            },
            "nir": {
                "href": f"{BUCKET}/test/B08.tif",
                "raster:bands": [dict(band)],
            },
            "scl": {
                "href": f"{BUCKET}/test/SCL.tif",
            },
        },
    }


def discover(items, links=None):

    def handler(request):

        assert request.method == "POST"

        return httpx.Response(
            200,
            json={
                "features": items,
                "links": links or [],
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        return Sentinel2Adapter(client).discover(
            GEOMETRY,
            "2025-02-01",
            "2025-02-28",
            coordinate_sharing_confirmed=True,
        )


def test_trusted_https_url():

    url = f"{BUCKET}/test/B04.tif"

    assert trusted_asset_url(url) == url


def test_trusted_s3_url_conversion():

    result = trusted_asset_url(
        "s3://e84-earth-search-sentinel-data/test/B04.tif"
    )

    assert result == f"{BUCKET}/test/B04.tif"


def test_untrusted_host_rejected():

    with pytest.raises(Sentinel2Error):

        trusted_asset_url(
            "https://example.com/B04.tif"
        )


def test_untrusted_bucket_rejected():

    with pytest.raises(Sentinel2Error):

        trusted_asset_url(
            "s3://other-bucket/B04.tif"
        )


def test_insecure_http_rejected():

    with pytest.raises(Sentinel2Error):

        trusted_asset_url(
            "http://e84-earth-search-sentinel-data."
            "s3.us-west-2.amazonaws.com/test/B04.tif"
        )


def test_non_tiff_asset_rejected():

    with pytest.raises(Sentinel2Error):

        trusted_asset_url(
            f"{BUCKET}/test/file.zip"
        )


def test_valid_field_geometry():

    field = validate_geometry(GEOMETRY)

    assert field.is_valid


def test_point_geometry_rejected():

    with pytest.raises(Sentinel2Error):

        validate_geometry({
            "type": "Point",
            "coordinates": [77.5, 10.5],
        })


def test_valid_date_range():

    result = validate_date_range(
        "2025-02-01",
        "2025-02-28",
    )

    assert result.startswith(
        "2025-02-01"
    )


def test_reversed_date_range_rejected():

    with pytest.raises(Sentinel2Error):

        validate_date_range(
            "2025-02-28",
            "2025-02-01",
        )


def test_excessive_date_range_rejected():

    with pytest.raises(Sentinel2Error):

        validate_date_range(
            "2025-01-01",
            "2025-12-31",
        )


def test_reflectance_metadata():

    scene = make_scene()

    encoding = get_encoding(
        scene["assets"]["red"]
    )

    assert encoding.scale == pytest.approx(0.0001)

    assert encoding.offset == pytest.approx(-0.1)


def test_missing_offset_rejected():

    scene = make_scene()

    del scene["assets"]["red"][
        "raster:bands"
    ][0]["offset"]

    with pytest.raises(Sentinel2Error):

        get_encoding(
            scene["assets"]["red"]
        )


def test_coordinate_consent_required():

    def handler(request):

        pytest.fail(
            "Network access without consent."
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = Sentinel2Adapter(client)

        with pytest.raises(
            Sentinel2Error,
            match="confirmation",
        ):

            adapter.discover(
                GEOMETRY,
                "2025-02-01",
                "2025-02-28",
            )


def test_scene_discovery():

    result = discover([
        make_scene(),
    ])

    assert len(result["scenes"]) == 1


def test_scene_cloud_ranking():

    result = discover([
        make_scene("cloudy", 80),
        make_scene("clearer", 5),
    ])

    assert result["scenes"][0][
        "id"
    ] == "clearer"


def test_missing_asset_excluded():

    scene = make_scene()

    del scene["assets"]["scl"]

    result = discover([scene])

    assert not result["scenes"]

    assert len(result["rejected"]) == 1


def test_other_collection_excluded():

    scene = make_scene()

    scene["collection"] = "sentinel-2-l2a"

    result = discover([scene])

    assert not result["scenes"]


def test_partial_field_coverage_excluded():

    scene = make_scene()

    scene["geometry"] = {
        "type": "Polygon",
        "coordinates": [[
            [77.495, 10.495],
            [77.500, 10.495],
            [77.500, 10.500],
            [77.495, 10.500],
            [77.495, 10.495],
        ]],
    }

    result = discover([scene])

    assert not result["scenes"]


def test_truncated_search_reported():

    result = discover(
        [make_scene()],
        links=[{
            "rel": "next",
            "href": "https://example.invalid/next",
        }],
    )

    assert result["search_truncated"] is True


def test_duplicate_scenes_removed():

    scene = make_scene()

    result = discover([
        scene,
        copy.deepcopy(scene),
    ])

    assert len(result["scenes"]) == 1


def test_provider_failure():

    def handler(request):

        return httpx.Response(503)

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as client:

        adapter = Sentinel2Adapter(client)

        with pytest.raises(
            Sentinel2Error,
            match="search failed",
        ):

            adapter.discover(
                GEOMETRY,
                "2025-02-01",
                "2025-02-28",
                coordinate_sharing_confirmed=True,
            )
