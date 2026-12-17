# GeoFarmX Initial Data Source Catalogue

## 1. Purpose

This document records the initial real-world
scientific dataset candidates registered by GeoFarmX.

## 2. Registered Sources

| Source | Category | Access Method |
|---|---|---|
| Open-Meteo Forecast | Weather | API |
| ERA5-Land | Climate | CDS API |
| Sentinel-2 L2A | Satellite | STAC |
| SoilGrids | Soil | Download |
| Copernicus DEM GLO-30 | Terrain | Download |
| HydroBASINS | Hydrology | Download |
| FAO GAEZ v5 | Crop | Download |
| geoBoundaries India | Administrative | API |
| India Soil Health Card | Soil | Manual |

## 3. Official Documentation

- https://open-meteo.com/en/docs
- https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land
- https://documentation.dataspace.copernicus.eu/APIs/STAC.html
- https://docs.isric.org/globaldata/soilgrids/
- https://documentation.dataspace.copernicus.eu/Data/Others/CCM.html
- https://www.hydrosheds.org/products/hydrobasins
- https://data.fao.org/catalog/dataset/gaez-v5-master-config
- https://www.geoboundaries.org/api
- https://soilhealth.dac.gov.in/

## 4. Geographic Strategy

The catalogue combines global baseline datasets
with country-specific sources for India.

No particular pilot district or village
has been finalized.

Regional sources will be added according to
the availability of trustworthy datasets and
the selected pilot region.

## 5. Data Source Status

All initial sources are registered as candidates
and disabled for operational selection.

External access and licensing must be verified
before source activation.

## 6. Scientific Limitations

- Weather forecasts represent model predictions.
- Reanalysis is not direct farm measurement.
- SoilGrids provides regional soil context.
- Satellite imagery requires quality screening.
- Digital surface elevation is not survey elevation.
- Hydrological basin membership does not establish
  farm water availability.
- Crop suitability models do not measure actual yield.
- Administrative boundaries may vary by dataset version.
- Farmer soil reports require authorization and provenance.

## 7. Catalogue Management

The catalogue seeder provides:

- Dry-run metadata validation.
- Explicit database registration.
- Duplicate prevention.
- Transaction-aware persistence.
- Preservation of existing source records.
- Disabled initial registration status.

## 8. Pending Work

- Provider-specific access verification.
- Licence review and activation.
- Administrative boundary import.
- Source selection and ranking.
- Provider acquisition adapters.
- Environmental data preprocessing.
- Farm-level evaluation.