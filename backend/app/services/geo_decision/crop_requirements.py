"""Governed scientific crop reference requirements."""

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType


REQUIREMENTS_VERSION = "ecocrop_reference_v1"

SOURCE_PROVIDER = "FAO EcoCrop"

SOURCE_REVIEW_DATE = "2026-12-20"


class CropRequirementsError(ValueError):
    """Invalid or unsupported crop requirements."""


@dataclass(frozen=True, slots=True)
class ReferenceRange:

    variable: str
    unit: str

    absolute_min: float
    optimal_min: float
    optimal_max: float
    absolute_max: float

    interpretation: str

    def __post_init__(self):

        values = (
            self.absolute_min,
            self.optimal_min,
            self.optimal_max,
            self.absolute_max,
        )

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(value)
            for value in values
        ):
            raise CropRequirementsError(
                "Invalid reference range."
            )

        if not (
            self.absolute_min
            <= self.optimal_min
            <= self.optimal_max
            <= self.absolute_max
        ):
            raise CropRequirementsError(
                "Inconsistent reference range."
            )

        if not self.variable or not self.unit:
            raise CropRequirementsError(
                "Variable and unit are required."
            )


@dataclass(frozen=True, slots=True)
class CropRequirements:

    crop_code: str
    gaez_crop_code: str

    common_name: str
    scientific_name: str

    ecocrop_id: int

    requirements: tuple[ReferenceRange, ...]

    @property
    def source_url(self):

        return (
            "https://ecocrop.apps.fao.org/"
            f"ecocrop/srv/en/dataSheet?id={self.ecocrop_id}"
        )

    @property
    def identity_source_url(self):

        return (
            "https://ecocrop.apps.fao.org/"
            f"ecocrop/srv/en/cropView?id={self.ecocrop_id}"
        )


def temperature(a, b, c, d):

    return ReferenceRange(
        variable="temperature",
        unit="degC",
        absolute_min=a,
        optimal_min=b,
        optimal_max=c,
        absolute_max=d,
        interpretation=(
            "Published species-level temperature reference. "
            "Temporal aggregation compatibility must be "
            "established before evaluation."
        ),
    )


def rainfall(a, b, c, d):

    return ReferenceRange(
        variable="annual_precipitation",
        unit="mm/year",
        absolute_min=a,
        optimal_min=b,
        optimal_max=c,
        absolute_max=d,
        interpretation=(
            "Published annual rainfall reference. "
            "Requires compatible complete-year evidence. "
            "Does not establish crop water demand "
            "or irrigation availability."
        ),
    )


def soil_ph(a, b, c, d):

    return ReferenceRange(
        variable="soil_ph",
        unit="pH",
        absolute_min=a,
        optimal_min=b,
        optimal_max=c,
        absolute_max=d,
        interpretation=(
            "Published soil pH reference. "
            "Measurement method, depth, spatial support "
            "and evidence quality must be reviewed."
        ),
    )


CROP_REQUIREMENTS = MappingProxyType({

    "csv": CropRequirements(
        crop_code="csv",
        gaez_crop_code="CSV",
        common_name="Cassava",
        scientific_name="Manihot esculenta",
        ecocrop_id=1420,
        requirements=(
            temperature(10, 20, 29, 35),
            rainfall(500, 1000, 1500, 5000),
            soil_ph(4, 5.5, 8, 9),
        ),
    ),

    "soy": CropRequirements(
        crop_code="soy",
        gaez_crop_code="SOY",
        common_name="Soybean",
        scientific_name="Glycine max",
        ecocrop_id=1150,
        requirements=(
            temperature(10, 20, 33, 38),
            rainfall(450, 600, 1500, 1800),
            soil_ph(4.5, 5.5, 6.5, 8.4),
        ),
    ),

    "alf": CropRequirements(
        crop_code="alf",
        gaez_crop_code="ALF",
        common_name="Alfalfa",
        scientific_name="Medicago sativa",
        ecocrop_id=1428,
        requirements=(
            temperature(5, 21, 27, 45),
            rainfall(350, 600, 1200, 2700),
            soil_ph(4.3, 6.5, 7.5, 8.7),
        ),
    ),

})


def get_crop_requirements(
    crop_code: str,
) -> CropRequirements:

    if not isinstance(crop_code, str):

        raise CropRequirementsError(
            "Crop code must be a string."
        )

    if crop_code not in CROP_REQUIREMENTS:

        raise CropRequirementsError(
            "Unsupported scientific crop reference."
        )

    return CROP_REQUIREMENTS[crop_code]


SCIENTIFIC_LIMITATIONS = (

    "Reference ranges are species-level published "
    "environmental information.",

    "References are not locally calibrated "
    "cultivar-specific requirements.",

    "Reference ranges do not provide independent "
    "confirmation of GAEZ suitability estimates.",

    "Published absolute ranges are not guaranteed "
    "biological survival thresholds.",

    "No compatibility, suitability score, yield "
    "prediction or recommendation is produced "
    "by this registry.",

)
