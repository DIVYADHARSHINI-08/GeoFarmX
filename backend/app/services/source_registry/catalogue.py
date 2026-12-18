from app.services.source_registry.metadata import (
    SourceMetadata,
)


def numeric_variable(
    code: str,
    name: str,
    unit: str,
    description: str | None = None,
) -> dict:

    return {
        "code": code,
        "name": name,
        "variable_type": "numeric",
        "unit": unit,
        "description": description,
    }


def categorical_variable(
    code: str,
    name: str,
) -> dict:

    return {
        "code": code,
        "name": name,
        "variable_type": "categorical",
    }


def build_catalogue() -> tuple[SourceMetadata, ...]:

    definitions = [

        # =====================================
        # 1. Open-Meteo Forecast
        # =====================================

        {
            "source_code": "open_meteo_forecast",
            "provider": "Open-Meteo",
            "dataset_name": "Weather Forecast API",
            "category": "weather",

            "description": (
                "Geographical weather forecast "
                "and atmospheric variables."
            ),

            "coverage": {
                "scope": "global",
                "description": (
                    "Global forecast coverage; "
                    "resolution varies by model "
                    "and requested location."
                ),
            },

            "evidence_type": "model_prediction",

            "variables": [
                numeric_variable(
                    "temperature_2m",
                    "Air temperature at 2 metres",
                    "degC",
                ),
                numeric_variable(
                    "relative_humidity_2m",
                    "Relative humidity",
                    "%",
                ),
                numeric_variable(
                    "precipitation",
                    "Precipitation",
                    "mm",
                ),
                numeric_variable(
                    "wind_speed_10m",
                    "Wind speed at 10 metres",
                    "km/h",
                ),
            ],

            "temporal_resolution": "hourly",

            "access_method": "api",

            "access_url": (
                "https://api.open-meteo.com/v1/forecast"
            ),

            "documentation_url": (
                "https://open-meteo.com/en/docs"
            ),

            "license_name": "CC BY 4.0",

            "license_url": (
                "https://creativecommons.org/licenses/by/4.0/"
            ),

            "attribution": "Weather data by Open-Meteo",

            "limitations": [
                "Forecast values are model predictions.",
                "Native resolution varies by weather model.",
                "Free API usage is subject to non-commercial terms.",
            ],
        },


        # =====================================
        # 2. ERA5-Land
        # =====================================

        {
            "source_code": "era5_land_hourly",
            "provider": "ECMWF / Copernicus",
            "dataset_name": "ERA5-Land Hourly Data",
            "category": "climate",

            "description": (
                "Historical land-surface "
                "climate reanalysis."
            ),

            "coverage": {
                "scope": "global",
                "description": (
                    "Global land-surface reanalysis."
                ),
            },

            "evidence_type": "reanalysis",

            "variables": [
                numeric_variable(
                    "temperature_2m",
                    "Air temperature at 2 metres",
                    "K",
                ),
                numeric_variable(
                    "total_precipitation",
                    "Total precipitation",
                    "m",
                ),
                numeric_variable(
                    "surface_solar_radiation_downwards",
                    "Surface solar radiation",
                    "J/m2",
                ),
            ],

            "spatial_resolution": {
                "value": 0.1,
                "unit": "degree",
            },

            "temporal_resolution": "hourly",

            "update_frequency": "daily",

            "access_method": "api",

            "documentation_url": (
                "https://cds.climate.copernicus.eu/"
                "datasets/reanalysis-era5-land"
            ),

            "license_name": "CC BY",

            "attribution": (
                "Copernicus Climate Change Service "
                "and ECMWF"
            ),

            "limitations": [
                "Reanalysis is not direct farm measurement.",
                "CDS account and licence acceptance are required.",
                "Accumulated variables require temporal processing.",
            ],
        },


        # =====================================
        # 3. Sentinel-2 Level-2A
        # =====================================

        {
            "source_code": "sentinel2_l2a",
            "provider": "Copernicus / ESA",
            "dataset_name": "Sentinel-2 Level-2A",
            "dataset_version": "sentinel-2-c1-l2a",
            "category": "satellite",

            "description": (
                "Sentinel-2 Collection 1 Level-2A "
                "surface reflectance accessed through "
                "Element 84 Earth Search."
            ),

            "coverage": {
                "scope": "global",
                "description": (
                    "Coverage depends on available "
                    "satellite acquisitions and usable pixels."
                ),
            },

            "evidence_type": "satellite_estimate",

            "variables": [
                {
                    "code": "b04",
                    "name": "Red surface reflectance",
                    "variable_type": "numeric",
                    "unit": "1",
                    "canonical_unit": "1",
                    "description": "Sentinel-2 B04 reflectance.",
                },
                {
                    "code": "b08",
                    "name": "Near-infrared surface reflectance",
                    "variable_type": "numeric",
                    "unit": "1",
                    "canonical_unit": "1",
                    "description": "Sentinel-2 B08 reflectance.",
                },
                {
                    "code": "ndvi",
                    "name": "Normalized Difference Vegetation Index",
                    "variable_type": "numeric",
                    "unit": "1",
                    "canonical_unit": "1",
                    "evidence_type": "derived_indicator",
                    "description": (
                        "Derived from calibrated red and "
                        "near-infrared surface reflectance "
                        "after scene classification masking."
                    ),
                },
            ],

            "spatial_resolution": {
                "value": 10,
                "unit": "m",
            },

            "temporal_resolution": (
                "Satellite acquisition dependent"
            ),

            "access_method": "stac",

            "access_url": (
                "https://earth-search.aws.element84.com/v1"
            ),

            "attribution": (
                "Contains modified Copernicus Sentinel data [Year]"
            ),

            "limitations": [
                "Collection 1 reflectance metadata must be respected.",
                "Cloud and shadow screening is required.",
                "Scene classification has a native 20 m resolution.",
                "Valid pixel thresholds must be satisfied.",
                "STAC discovery does not guarantee asset access.",
                "NDVI is not a direct field measurement.",
                "NDVI is not a direct disease diagnosis.",
                "NDVI alone cannot determine crop yield.",
            ],
        },


        # =====================================
        # 4. ISRIC SoilGrids
        # =====================================

        {
            "source_code": "soilgrids_global",
            "provider": "ISRIC World Soil Information",
            "dataset_name": "SoilGrids",
            "category": "soil",

            "description": (
                "Global model-derived soil property "
                "prediction maps."
            ),

            "coverage": {
                "scope": "global",
            },

            "evidence_type": "model_prediction",

            "variables": [
                numeric_variable(
                    "phh2o",
                    "Soil pH in water",
                    "pH x 10",
                    "Raw mapped SoilGrids units.",
                ),
                numeric_variable(
                    "soc",
                    "Soil organic carbon content",
                    "dg/kg",
                ),
                numeric_variable(
                    "clay",
                    "Clay content",
                    "g/kg",
                ),
                numeric_variable(
                    "sand",
                    "Sand content",
                    "g/kg",
                ),
                numeric_variable(
                    "silt",
                    "Silt content",
                    "g/kg",
                ),
                numeric_variable(
                    "nitrogen",
                    "Total soil nitrogen",
                    "cg/kg",
                ),
            ],

            "spatial_resolution": {
                "value": 250,
                "unit": "m",
            },

            "access_method": "download",

            "access_url": (
                "https://files.isric.org/"
                "soilgrids/latest/data/"
            ),

            "documentation_url": (
                "https://docs.isric.org/"
                "globaldata/soilgrids/"
            ),

            "license_name": "CC BY 4.0",

            "license_url": (
                "https://creativecommons.org/licenses/by/4.0/"
            ),

            "attribution": "ISRIC SoilGrids",

            "limitations": [
                "Use as coarse regional soil context only.",
                "Not a substitute for farm-level soil testing.",
                "Depth and prediction quantile must be recorded.",
                "Raw mapped units require normalization.",
                "Total nitrogen is not plant-available nitrogen.",
            ],
        },


        # =====================================
        # 5. Copernicus DEM
        # =====================================

        {
            "source_code": "copernicus_dem_glo30",
            "provider": "Copernicus",
            "dataset_name": "Copernicus DEM GLO-30",
            "category": "terrain",

            "description": (
                "Digital surface elevation model."
            ),

            "coverage": {
                "scope": "global",
                "description": (
                    "Public tile availability "
                    "must be verified."
                ),
            },

            "evidence_type": "derived_indicator",

            "variables": [
                numeric_variable(
                    "elevation",
                    "Mean surface elevation",
                    "m",
                    "Field-level DSM mean elevation."
                ),
                numeric_variable(
                    "slope",
                    "Mean terrain slope",
                    "deg",
                    "Derived slope in degrees using metric distances."
                ),
                numeric_variable(
                    "aspect",
                    "Circular mean downhill aspect",
                    "deg",
                    "Derived slope direction clockwise from north."
                ),
            ],

            "spatial_resolution": {
                "value": 30,
                "unit": "m",
            },

            "temporal_resolution": "static",

            "access_method": "download",

            "documentation_url": (
                "https://documentation.dataspace."
                "copernicus.eu/Data/Others/CCM.html"
            ),

            "limitations": [
                "Digital surface model, not bare-earth survey.",
                "Access restrictions must be checked.",
                "Slope must be derived during processing.",
                "Resolution does not imply survey accuracy.",
            ],
        },


        # =====================================
        # 6. HydroBASINS
        # =====================================

        {
            "source_code": "hydrobasins_global",
            "provider": "HydroSHEDS",
            "dataset_name": "HydroBASINS",
            "category": "water",

            "description": (
                "Hierarchical river sub-basin "
                "boundary polygons."
            ),

            "coverage": {
                "scope": "global",
            },

            "evidence_type": "derived_indicator",

            "variables": [
                categorical_variable(
                    "basin_id",
                    "Hydrological basin identifier",
                ),
            ],

            "access_method": "download",

            "documentation_url": (
                "https://www.hydrosheds.org/"
                "products/hydrobasins"
            ),

            "limitations": [
                "Basin polygons do not measure field water availability.",
                "A basin hierarchy level must be selected.",
                "Dataset version must be recorded during acquisition.",
            ],
        },


        # =====================================
        # 7. FAO GAEZ v5
        # =====================================

        {
            "source_code": "fao_gaez_v5",
            "provider": "FAO / IIASA",
            "dataset_name": "Global Agro-Ecological Zones",
            "dataset_version": "5",
            "category": "crop",

            "description": (
                "Model-based crop suitability "
                "and agricultural productivity context."
            ),

            "coverage": {
                "scope": "global",
            },

            "evidence_type": "model_prediction",

            "variables": [
                categorical_variable(
                    "suitability_class",
                    "Crop suitability class",
                ),

                {
                    "code": "gaez_suitability_index",
                    "name": "GAEZ crop suitability index",
                    "variable_type": "numeric",
                    "unit": "1",
                    "canonical_unit": "1",
                    "evidence_type": "derived_indicator",
                    "description": (
                        "Area-weighted regional GAEZ v5 "
                        "crop suitability index. Native raster "
                        "range 0-10000 is converted to 0-100 "
                        "using a factor of 0.01. Crop, historical "
                        "reference period and management scenario "
                        "must be preserved. Not a direct field "
                        "measurement or crop recommendation."
                    ),
                },
            ],

            "access_method": "download",

            "documentation_url": (
                "https://data.fao.org/catalog/dataset/"
                "gaez-v5-master-config"
            ),

            "limitations": [
                "Crop and management scenarios must be specified.",
                "Not a direct measurement of farm yield.",
                "Layer-specific resolution and terms require review.",
            ],
        },

                # =====================================
        # NWIC India administrative boundaries
        # =====================================

        {
            "source_code": "nwic_india_administrative",

            "provider": "NWIC / Survey of India",

            "dataset_name": (
                "India State and District "
                "Administrative Boundaries"
            ),

            "category": "administrative",

            "description": (
                "Administrative boundary datasets "
                "published through the National Water "
                "Data Portal, with state and district "
                "identifiers and polygon geometries."
            ),

            "coverage": {
                "scope": "country",
                "country_codes": ["IN"],
            },

            "evidence_type": "administrative_record",

            "variables": [

                categorical_variable(
                    "administrative_name",
                    "Administrative region name",
                ),

                categorical_variable(
                    "state_code",
                    "Source administrative state code",
                ),

                categorical_variable(
                    "district_code",
                    "Source administrative district code",
                ),

                categorical_variable(
                    "source_object_id",
                    "Provider-specific feature identifier",
                ),

            ],

            "access_method": "download",

            "access_url": (
                "https://nwdp.nwic.gov.in/"
                "dataset/state-boundary"
            ),

            "documentation_url": (
                "https://nwdp.nwic.gov.in/"
                "dataset/district-boundary"
            ),

            "limitations": [

                "Native coordinate reference system "
                "requires transformation for GeoFarmX.",

                "Downloaded dataset versions and "
                "checksums must be preserved.",

                "Dataset reference-year completeness "
                "has not been independently established.",

                "District codes are not necessarily "
                "unique across all source features.",

                "Special administrative classifications "
                "require additional verification.",

                "Derived national administrative "
                "coverage is not an independently "
                "verified international boundary.",

                "Dataset-specific reuse approval "
                "is required before activation.",

            ],
        },


        # =====================================
        # 8. India administrative boundaries
        # =====================================

        {
            "source_code": "geoboundaries_india",
            "provider": "geoBoundaries",
            "dataset_name": (
                "gbOpen India Administrative Boundaries"
            ),
            "category": "administrative",

            "description": (
                "Candidate administrative boundary "
                "dataset for the India prototype."
            ),

            "coverage": {
                "scope": "country",
                "country_codes": ["IN"],
            },

            "evidence_type": "administrative_record",

            "variables": [
                categorical_variable(
                    "administrative_name",
                    "Administrative region name",
                ),
            ],

            "access_method": "api",

            "access_url": (
                "https://www.geoboundaries.org/"
                "api/current/gbOpen/"
            ),

            "documentation_url": (
                "https://www.geoboundaries.org/api"
            ),

            "limitations": [
                "Administrative levels require validation.",
                "Boundary interpretation is not legally authoritative.",
                "Pin the downloaded release for reproducibility.",
                "Provider API uses ISO-3 country identifiers.",
            ],
        },


        # =====================================
        # 9. India Soil Health Card
        # =====================================

        {
            "source_code": "india_soil_health_card",
            "provider": "Government of India",
            "dataset_name": "Soil Health Card",
            "category": "soil",

            "description": (
                "Authorized farmer-provided "
                "soil laboratory report information."
            ),

            "coverage": {
                "scope": "country",
                "country_codes": ["IN"],
            },

            "evidence_type": "user_provided",

            "variables": [
                numeric_variable(
                    "soil_ph",
                    "Measured soil pH",
                    "1",
                ),
            ],

            "access_method": "manual",

            "documentation_url": (
                "https://soilhealth.dac.gov.in/"
            ),

            "limitations": [
                "Farmer authorization is required.",
                "No automated access to private records.",
                "Original report and sample date must be retained.",
                "Additional variables require unit verification.",
            ],
        },
    ]

    from app.services.source_registry.climate_catalogue import (
        historical_climate_definitions,
    )

    definitions.extend(
        historical_climate_definitions()
    )

    return tuple(
        SourceMetadata.model_validate(definition)
        for definition in definitions
    )
