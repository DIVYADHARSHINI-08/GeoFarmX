"""Scientific and governance tests for the GAEZ catalogue."""

from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.mapping import (
    map_source_variables,
)


def get_gaez_source():

    matches = [

        source

        for source in build_catalogue()

        if source.source_code == "fao_gaez_v5"

    ]

    assert len(matches) == 1

    return matches[0]


def get_variables():

    return {

        item["code"]: item

        for item in map_source_variables(
            get_gaez_source()
        )

    }


def test_gaez_source_identity():

    source = get_gaez_source()

    assert source.dataset_version == "5"

    assert source.category.value == "crop"


def test_original_class_variable_preserved():

    variable = get_variables()[
        "suitability_class"
    ]

    assert variable["data_kind"] == "categorical"

    assert variable["evidence_type"] == "model_prediction"


def test_gaez_numeric_variable_registered():

    variable = get_variables()[
        "gaez_suitability_index"
    ]

    assert variable["data_kind"] == "numeric"


def test_gaez_dimensionless_units():

    variable = get_variables()[
        "gaez_suitability_index"
    ]

    assert variable["native_unit"] == "1"

    assert variable["canonical_unit"] == "1"


def test_gaez_evidence_type():

    variable = get_variables()[
        "gaez_suitability_index"
    ]

    assert variable["evidence_type"] == "derived_indicator"


def test_gaez_scientific_limitations():

    variable = get_variables()[
        "gaez_suitability_index"
    ]

    description = variable["description"]

    assert "0-10000" in description

    assert "0-100" in description

    assert "0.01" in description

    assert "recommendation" in description


def test_gaez_variables_unique():

    variables = map_source_variables(
        get_gaez_source()
    )

    codes = [
        variable["code"]
        for variable in variables
    ]

    assert len(codes) == len(set(codes))
