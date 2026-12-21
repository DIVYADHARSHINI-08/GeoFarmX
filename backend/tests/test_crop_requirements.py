from dataclasses import FrozenInstanceError

import pytest

from app.services.geo_decision.crop_requirements import (
    CROP_REQUIREMENTS,
    REQUIREMENTS_VERSION,
    SOURCE_PROVIDER,
    ReferenceRange,
    CropRequirementsError,
    get_crop_requirements,
)


def test_registry_version():

    assert REQUIREMENTS_VERSION == "ecocrop_reference_v1"

    assert SOURCE_PROVIDER == "FAO EcoCrop"


def test_exact_crop_catalogue():

    assert set(CROP_REQUIREMENTS) == {
        "csv", "soy", "alf"
    }


@pytest.mark.parametrize(
    "code,provider_code,name,scientific_name,source_id",
    [
        (
            "csv", "CSV", "Cassava",
            "Manihot esculenta", 1420,
        ),
        (
            "soy", "SOY", "Soybean",
            "Glycine max", 1150,
        ),
        (
            "alf", "ALF", "Alfalfa",
            "Medicago sativa", 1428,
        ),
    ],
)
def test_verified_crop_identity(
    code,
    provider_code,
    name,
    scientific_name,
    source_id,
):

    reference = get_crop_requirements(code)

    assert reference.crop_code == code

    assert reference.gaez_crop_code == provider_code

    assert reference.common_name == name

    assert reference.scientific_name == scientific_name

    assert reference.ecocrop_id == source_id

    assert reference.source_url.endswith(
        f"id={source_id}"
    )


@pytest.mark.parametrize(
    "code,variable,unit,expected",
    [
        (
            "csv", "temperature", "degC",
            (10, 20, 29, 35),
        ),
        (
            "csv", "annual_precipitation", "mm/year",
            (500, 1000, 1500, 5000),
        ),
        (
            "csv", "soil_ph", "pH",
            (4, 5.5, 8, 9),
        ),
        (
            "soy", "temperature", "degC",
            (10, 20, 33, 38),
        ),
        (
            "soy", "annual_precipitation", "mm/year",
            (450, 600, 1500, 1800),
        ),
        (
            "soy", "soil_ph", "pH",
            (4.5, 5.5, 6.5, 8.4),
        ),
        (
            "alf", "temperature", "degC",
            (5, 21, 27, 45),
        ),
        (
            "alf", "annual_precipitation", "mm/year",
            (350, 600, 1200, 2700),
        ),
        (
            "alf", "soil_ph", "pH",
            (4.3, 6.5, 7.5, 8.7),
        ),
    ],
)
def test_official_reference_ranges(
    code, variable, unit, expected
):

    crop = get_crop_requirements(code)

    matches = [
        item for item in crop.requirements
        if item.variable == variable
    ]

    assert len(matches) == 1

    requirement = matches[0]

    assert requirement.unit == unit

    assert (
        requirement.absolute_min,
        requirement.optimal_min,
        requirement.optimal_max,
        requirement.absolute_max,
    ) == expected

    assert requirement.interpretation


@pytest.mark.parametrize(
    "code",
    [
        "unknown",
        "rice",
        "maize",
        "",
        None,
        True,
        123,
        "CSV",
    ],
)
def test_unsupported_crop_rejected(code):

    with pytest.raises(CropRequirementsError):

        get_crop_requirements(code)


@pytest.mark.parametrize(
    "values",
    [
        (20, 10, 30, 40),
        (10, 30, 20, 40),
        (10, 20, 40, 30),
        (True, 20, 30, 40),
        (float("nan"), 20, 30, 40),
        (10, 20, 30, float("inf")),
        ("10", 20, 30, 40),
        (None, 20, 30, 40),
    ],
)
def test_invalid_reference_range(values):

    with pytest.raises(CropRequirementsError):

        ReferenceRange(
            variable="temperature",
            unit="degC",
            absolute_min=values[0],
            optimal_min=values[1],
            optimal_max=values[2],
            absolute_max=values[3],
            interpretation="Test reference.",
        )


def test_registry_cannot_be_modified():

    with pytest.raises(TypeError):

        CROP_REQUIREMENTS["other"] = None


def test_crop_reference_is_immutable():

    crop = get_crop_requirements("csv")

    with pytest.raises(FrozenInstanceError):

        crop.common_name = "Invalid"


def test_reference_range_is_immutable():

    requirement = get_crop_requirements(
        "csv"
    ).requirements[0]

    with pytest.raises(FrozenInstanceError):

        requirement.optimal_max = 999


@pytest.mark.parametrize(
    "code",
    ["csv", "soy", "alf"],
)
def test_requirement_variables_are_unique(code):

    crop = get_crop_requirements(code)

    assert len(crop.requirements) == 3

    assert {
        item.variable
        for item in crop.requirements
    } == {
        "temperature",
        "annual_precipitation",
        "soil_ph",
    }
