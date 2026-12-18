"""Historical climate source catalogue definitions."""

ERA5_LAND_SOURCE_CODE = "open_meteo_era5_land_daily"

ERA5_SOURCE_CODE = "open_meteo_era5_daily"

HISTORICAL_ENDPOINT = (
    "https://archive-api.open-meteo.com/v1/archive"
)


def variable(code, name, unit, canonical_unit):

    return {

        "code": code,

        "name": name,

        "variable_type": "numeric",

        "unit": unit,

        "canonical_unit": canonical_unit,

        "evidence_type": "reanalysis",

    }


def historical_climate_definitions():

    common = {

        "provider": "ECMWF / Copernicus via Open-Meteo",

        "category": "climate",

        "evidence_type": "reanalysis",

        "temporal_resolution": "daily",

        "access_method": "api",

        "access_url": HISTORICAL_ENDPOINT,

        "documentation_url": (

            "https://open-meteo.com/en/docs/"

            "historical-weather-api"

        ),

        "license_name": "CC BY 4.0",

        "license_url": (

            "https://creativecommons.org/licenses/by/4.0/"

        ),

        "attribution": (

            "Copernicus Climate Change Service and ECMWF "

            "via Open-Meteo"

        ),

        "access_status": "unverified",

        "license_status": "unverified",

        "status": "candidate",

    }

    land = {

        **common,

        "source_code": ERA5_LAND_SOURCE_CODE,

        "dataset_name": "ERA5-Land Daily Historical Temperature",

        "description": (

            "Daily temperature aggregations retrieved "

            "from ERA5-Land through Open-Meteo."

        ),

        "coverage": {

            "scope": "global",

            "description": "Global land-surface coverage.",

        },

        "spatial_resolution": {

            "value": 0.1,

            "unit": "degree",

        },

        "variables": [

            variable(

                "temperature_2m_min",

                "Daily minimum air temperature",

                "\u00b0C",

                "degC",

            ),

            variable(

                "temperature_2m_mean",

                "Daily mean air temperature",

                "\u00b0C",

                "degC",

            ),

            variable(

                "temperature_2m_max",

                "Daily maximum air temperature",

                "\u00b0C",

                "degC",

            ),

        ],

        "limitations": [

            "Reanalysis estimates, not direct field observations.",

            "Nominal spatial resolution is 0.1 degree.",

            "Daily aggregation is provided by Open-Meteo.",

            "Model selection must be explicit.",

            "Statistical elevation downscaling is disabled.",

            "Free hosted API access is subject to non-commercial terms.",

            "Production deployment requires separate access review.",

        ],

    }

    atmosphere = {

        **common,

        "source_code": ERA5_SOURCE_CODE,

        "dataset_name": "ERA5 Daily Historical Climate",

        "description": (

            "Daily precipitation, rainfall, radiation "

            "and wind statistics retrieved from ERA5 "

            "through Open-Meteo."

        ),

        "coverage": {

            "scope": "global",

            "description": "Global atmospheric reanalysis coverage.",

        },

        "spatial_resolution": {

            "value": 0.25,

            "unit": "degree",

        },

        "variables": [

            variable(

                "rain_sum",

                "Daily rainfall",

                "mm",

                "mm",

            ),

            variable(

                "precipitation_sum",

                "Daily total precipitation",

                "mm",

                "mm",

            ),

            variable(

                "shortwave_radiation_sum",

                "Daily shortwave solar radiation",

                "MJ/m\u00b2",

                "MJ/m2",

            ),

            variable(

                "wind_speed_10m_max",

                "Daily maximum wind speed",

                "km/h",

                "km/h",

            ),

        ],

        "limitations": [

            "Reanalysis estimates, not direct field observations.",

            "Nominal spatial resolution is 0.25 degree.",

            "Daily aggregation is provided by Open-Meteo.",

            "Rainfall and total precipitation remain distinct variables.",

            "Model selection must be explicit.",

            "Free hosted API access is subject to non-commercial terms.",

            "Production deployment requires separate access review.",

        ],

    }

    return (land, atmosphere)
