"""
Tests for GeoFarmX agricultural variable matching.
"""

from uuid import uuid4

import pytest

from app.models.source_variable import SourceVariable

from app.services.source_registry.variable_matcher import (
    match_source_variables,
)


def make_variable(
    source_id,
    code,
    *,
    enabled=True,
    native_unit="degC",
    canonical_unit="degC",
    evidence_type="model_prediction",
):

    return SourceVariable(
        id=uuid4(),
        source_id=source_id,
        code=code,
        display_name=code.replace("_", " ").title(),
        provider_variable_name=code,
        native_unit=native_unit,
        canonical_unit=canonical_unit,
        data_kind="numeric",
        evidence_type=evidence_type,
        is_enabled=enabled,
    )


def test_complete_variable_match():

    source_id = uuid4()

    variables = [
        make_variable(
            source_id,
            "temperature_2m",
        ),
        make_variable(
            source_id,
            "precipitation",
            native_unit="mm",
            canonical_unit="mm",
        ),
    ]

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "temperature_2m",
            "precipitation",
        ],
        source_variables=variables,
    )

    assert result.matched_count == 2

    assert result.missing_count == 0

    assert result.is_complete_match

    assert result.match_percentage == 100.0


def test_partial_variable_match():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "temperature_2m",
            "soil_ph",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
            ),
        ],
    )

    assert result.matched_count == 1

    assert result.missing_variable_codes == [
        "soil_ph"
    ]

    assert result.has_matches

    assert not result.is_complete_match

    assert result.match_percentage == 50.0


def test_no_matching_variables():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "soil_ph",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
            ),
        ],
    )

    assert not result.has_matches

    assert result.match_percentage == 0.0

    assert result.missing_variable_codes == [
        "soil_ph"
    ]


def test_disabled_variable_excluded():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "temperature_2m",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
                enabled=False,
            ),
        ],
    )

    assert result.matched_count == 0

    assert result.missing_count == 1


def test_native_and_canonical_units_preserved():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "temperature_2m",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
                native_unit="K",
                canonical_unit="degC",
                evidence_type="reanalysis",
            ),
        ],
    )

    variable = result.matched_variables[0]

    assert variable.native_unit == "K"

    assert variable.canonical_unit == "degC"


def test_evidence_type_preserved():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "temperature_2m",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
                evidence_type="reanalysis",
            ),
        ],
    )

    assert (
        result.matched_variables[0].evidence_type
        == "reanalysis"
    )


def test_requested_codes_normalized():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            " TEMPERATURE_2M ",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
            ),
        ],
    )

    assert result.is_complete_match


def test_request_order_preserved():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "precipitation",
            "temperature_2m",
        ],
        source_variables=[
            make_variable(
                source_id,
                "temperature_2m",
            ),
            make_variable(
                source_id,
                "precipitation",
            ),
        ],
    )

    assert [
        variable.code
        for variable in result.matched_variables
    ] == [
        "precipitation",
        "temperature_2m",
    ]


def test_wrong_source_variable_rejected():

    source_id = uuid4()

    with pytest.raises(
        ValueError,
        match="different data source",
    ):

        match_source_variables(
            source_id=source_id,
            requested_variable_codes=[
                "soil_ph",
            ],
            source_variables=[
                make_variable(
                    uuid4(),
                    "soil_ph",
                ),
            ],
        )


def test_duplicate_requested_variables_rejected():

    with pytest.raises(
        ValueError,
        match="must be unique",
    ):

        match_source_variables(
            source_id=uuid4(),
            requested_variable_codes=[
                "soil_ph",
                "SOIL_PH",
            ],
            source_variables=[],
        )


def test_duplicate_registered_variables_rejected():

    source_id = uuid4()

    with pytest.raises(
        ValueError,
        match="Duplicate registered",
    ):

        match_source_variables(
            source_id=source_id,
            requested_variable_codes=[
                "soil_ph",
            ],
            source_variables=[
                make_variable(
                    source_id,
                    "soil_ph",
                ),
                make_variable(
                    source_id,
                    "soil_ph",
                ),
            ],
        )


def test_empty_request_rejected():

    with pytest.raises(ValueError):

        match_source_variables(
            source_id=uuid4(),
            requested_variable_codes=[],
            source_variables=[],
        )


def test_no_registered_variables():

    result = match_source_variables(
        source_id=uuid4(),
        requested_variable_codes=[
            "soil_ph",
            "elevation",
        ],
        source_variables=[],
    )

    assert result.matched_count == 0

    assert result.missing_count == 2


def test_semantic_alias_not_assumed():

    source_id = uuid4()

    result = match_source_variables(
        source_id=source_id,
        requested_variable_codes=[
            "precipitation",
        ],
        source_variables=[
            make_variable(
                source_id,
                "total_precipitation",
            ),
        ],
    )

    assert result.matched_count == 0

    assert result.missing_count == 1


def test_blank_variable_code_rejected():

    with pytest.raises(ValueError):

        match_source_variables(
            source_id=uuid4(),
            requested_variable_codes=["   "],
            source_variables=[],
        )