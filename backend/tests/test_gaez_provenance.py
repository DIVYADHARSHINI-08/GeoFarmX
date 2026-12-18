
import pytest

from app.services.agriculture.gaez_adapter import (
    GAEZAdapterError,
    generation_pinned_url,
)


BASE = (
    "https://storage.googleapis.com/"
    "fao-gismgr-gaez-v5-data/test.tif"
)


def test_generation_pinned_url():

    result = generation_pinned_url({
        "url": BASE,
        "generation": "1760025718397412",
    })

    assert result == (
        BASE + "?generation=1760025718397412"
    )


@pytest.mark.parametrize(
    "generation",
    [None, "", "invalid", "-1", "0", True],
)
def test_invalid_generation(generation):

    with pytest.raises(GAEZAdapterError):

        generation_pinned_url({
            "url": BASE,
            "generation": generation,
        })


def test_external_url_rejected():

    with pytest.raises(GAEZAdapterError):

        generation_pinned_url({
            "url": "https://example.com/test.tif",
            "generation": "123",
        })


def test_existing_query_rejected():

    with pytest.raises(GAEZAdapterError):

        generation_pinned_url({
            "url": BASE + "?generation=10",
            "generation": "123",
        })
