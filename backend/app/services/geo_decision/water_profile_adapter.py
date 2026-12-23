"""Water analytical context reconstructed from a governed saved farm profile."""

from copy import deepcopy
from math import isfinite
from uuid import UUID

from app.services.geo_decision.water_analysis import (
    WaterAnalysisError,
    analyze_rainfall_distribution,
    require,
)

ADAPTER_VERSION = "water_profile_analysis_v1"
STATIC_VARIABLES = {
    "soil": ("clay", "sand", "silt", "soc"),
    "terrain": ("elevation", "slope", "aspect"),
}
STATIC_SOURCES = {
    "soil": "soilgrids_global",
    "terrain": "copernicus_dem_glo30",
}
UNAVAILABLE = {"no_data", "stale", "not_configured", "not_evaluated"}


def finite(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def identifier(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise WaterAnalysisError("Invalid water evidence identity.") from exc


def static_context(section, lookup):
    """Release only screened, linked static indicators matching raw values.

    lookup returns the stored observation by UUID. The original units and
    native spatial support are preserved; soil hydraulic parameters are not
    inferred from surface texture.
    """
    name = section.name
    require(name in STATIC_VARIABLES, "Unsupported static section.")
    indicators = section.data.get("indicators", {})
    require(isinstance(indicators, dict), "Invalid static indicator structure.")
    refs = {str(x.observation_id): x for x in section.observations}
    require(len(refs) == len(section.observations), "Duplicate static observation.")
    result = {}
    observation_ids = []
    for variable in STATIC_VARIABLES[name]:
        item = indicators.get(variable)
        unavailable = {
            "status": "insufficient_data",
            "value": None, "unit": None, "observation_id": None,
        }
        if section.status in UNAVAILABLE or item is None:
            result[variable] = unavailable
            continue
        require(isinstance(item, dict), "Invalid static indicator.")
        if item.get("disposition") != "usable":
            result[variable] = unavailable
            continue
        key = identifier(item.get("observation_id"))
        ref = refs.get(key)
        require(
            ref is not None and ref.disposition == "usable"
            and ref.value_status == "present"
            and ref.quality_status in ("good", "warning")
            and ref.variable_code == variable
            and ref.source_code == STATIC_SOURCES[name]
            and ref.temporal_kind == "static"
            and ref.unit == item.get("unit")
            and ref.quality_status == item.get("quality_status")
            and ref.evidence_type == item.get("evidence_type")
            and ref.spatial_support == item.get("spatial_support")
            and finite(item.get("value"))
            and isinstance(ref.unit, str) and bool(ref.unit.strip())
            and str(ref.acquisition_id) == section.data.get("selected_acquisition_id"),
            "Static snapshot evidence mismatch.",
        )
        observation = lookup(ref.observation_id)
        require(
            observation is not None
            and observation.id == ref.observation_id
            and observation.field_boundary_id == ref.field_boundary_id
            and observation.acquisition_id == ref.acquisition_id
            and observation.variable_code_snapshot == variable
            and observation.data_kind == "numeric"
            and observation.value_status == "present"
            and observation.quality_status == ref.quality_status
            and observation.temporal_kind == ref.temporal_kind
            and observation.evidence_type == ref.evidence_type
            and observation.spatial_support == ref.spatial_support
            and observation.unit == ref.unit
            and finite(observation.numeric_value)
            and observation.numeric_value == item["value"]
            and observation.processing_version == item.get("processing_version"),
            "Static observation and snapshot disagree.",
        )
        metadata = observation.processing_metadata or {}
        saved_metadata = item.get("metadata", {})
        require(isinstance(metadata, dict) and isinstance(saved_metadata, dict),
                "Invalid static processing metadata.")
        for field in ("depth", "depth_top_cm", "depth_bottom_cm",
                      "primary_statistic", "lower_quantile", "upper_quantile",
                      "valid_pixel_fraction"):
            if field in saved_metadata or field in metadata:
                require(saved_metadata.get(field) == metadata.get(field),
                        "Static processing metadata mismatch.")
        result[variable] = {
            "status": "available",
            "value": item["value"],
            "unit": ref.unit,
            "observation_id": key,
            "acquisition_id": str(ref.acquisition_id),
            "source_code": ref.source_code,
            "evidence_type": ref.evidence_type,
            "quality_status": ref.quality_status,
            "spatial_support": ref.spatial_support,
            "spatial_resolution_m": observation.spatial_resolution_m,
            "quality_flags": deepcopy(observation.quality_flags),
            "uncertainty_note": observation.uncertainty_note,
            "processing_version": observation.processing_version,
            "metadata": deepcopy(saved_metadata),
        }
        observation_ids.append(key)
    missing = [code for code, item in result.items()
               if item["status"] != "available"]
    return {
        "status": ("available" if not missing else
                   "partial" if observation_ids else "insufficient_data"),
        "profile_section_status": section.status,
        "indicators": result,
        "missing_variables": missing,
        "observation_ids": sorted(observation_ids),
        "limitations": list(section.limitations) + [
            "Static estimates are contextual indicators, not direct water measurements.",
            "No soil hydraulic parameters, infiltration, drainage rate or storage capacity are inferred.",
        ],
    }


def watershed_context(section):
    """Screen saved HydroBASINS references; never recalculate live geography."""
    data = section.data
    require(isinstance(data, dict), "Invalid watershed context.")
    original_status = data.get("status")
    result = {
        "status": "insufficient_data",
        "profile_section_status": section.status,
        "spatial_analysis_status": original_status,
        "levels": [],
        "context_reference_ids": [],
        "dataset_provenance": [],
        "quality_flags": [],
        "limitations": list(section.limitations) + [
            "HydroBASINS is historical watershed context, not measured water availability.",
            "No groundwater, discharge, runoff, irrigation supply or flood risk is inferred.",
            "Stored dataset references are screened; source archives and geometries are not independently reprocessed.",
        ],
    }
    if section.status in UNAVAILABLE or original_status in (
        "no_data", "not_configured", "outside_coverage", "inconsistent", None
    ):
        return result
    require(original_status in ("complete", "partial")
            and data.get("source_code") == "hydrobasins_global",
            "Unsupported watershed source or status.")
    require((original_status == "complete" and section.status == "available")
            or (original_status == "partial" and section.status == "partial"),
            "Watershed section status mismatch.")
    refs = {
        str(x.reference_id): x for x in section.context_references
        if x.reference_type == "hydrological_dataset"
        and x.source_code == "hydrobasins_global"
    }
    datasets = {}
    source_ids = set()
    provenance = data.get("dataset_provenance")
    require(isinstance(provenance, list), "Invalid watershed provenance.")
    for row in provenance:
        require(isinstance(row, dict), "Invalid watershed dataset.")
        key = identifier(row.get("dataset_id"))
        level = row.get("basin_level")
        ref = refs.get(key)
        require(type(level) is int and level in (6, 8)
                and level not in datasets and key not in source_ids
                and ref is not None
                and isinstance(ref.checksum_sha256, str)
                and len(ref.checksum_sha256) == 64
                and row.get("archive_sha256") == ref.checksum_sha256
                and row.get("dataset_version") == ref.dataset_version
                and row.get("attribution") == ref.attribution
                and row.get("license_name") == ref.license_identifier,
                "Watershed provenance mismatch.")
        datasets[level] = (key, {
            "dataset_id": key, "basin_level": level,
            "dataset_version": ref.dataset_version,
            "archive_sha256": ref.checksum_sha256,
            "attribution": ref.attribution,
            "license_identifier": ref.license_identifier,
        })
        source_ids.add(key)
    require(source_ids == set(refs) and set(datasets) == {6, 8},
            "Incomplete watershed dataset identity.")
    levels = data.get("levels")
    require(isinstance(levels, list) and len(levels) == 2,
            "Invalid watershed levels.")
    seen = set()
    used = set()
    for row in levels:
        require(isinstance(row, dict), "Invalid watershed level.")
        level = row.get("level")
        status = row.get("status")
        require(type(level) is int and level in datasets and level not in seen,
                "Duplicate or unexpected watershed level.")
        seen.add(level)
        require(status in ("complete", "partial", "no_data"),
                "Inconsistent watershed level.")
        if status == "no_data":
            require(row.get("basin_count") == 0 and row.get("basins") == [],
                    "Unexpected basins in a no-data level.")
            result["levels"].append({
                "level": level, "status": "no_data",
                "coverage_percent": None, "basins": [], "dominant_basin_id": None,
            })
            continue
        coverage = row.get("combined_coverage_percent")
        basins = row.get("basins")
        require(finite(coverage) and 0 < coverage <= 100
                and isinstance(basins, list) and bool(basins)
                and row.get("basin_count") == len(basins),
                "Invalid watershed coverage.")
        key = datasets[level][0]
        basin_ids = set()
        selected = []
        for basin in basins:
            require(isinstance(basin, dict), "Invalid basin record.")
            bid = basin.get("basin_id")
            fraction = basin.get("field_coverage_percent")
            area = basin.get("intersection_area_m2")
            require(isinstance(bid, str) and bool(bid) and bid not in basin_ids
                    and basin.get("level") == level and basin.get("dataset_id") == key
                    and finite(fraction) and 0 < fraction <= 100
                    and finite(area) and area > 0,
                    "Invalid basin identity or area.")
            basin_ids.add(bid)
            selected.append({
                "basin_id": bid,
                "pfaf_id": basin.get("pfaf_id"),
                "field_coverage_percent": fraction,
                "intersection_area_m2": area,
                "dataset_id": key,
                "geometry_repaired": basin.get("geometry_repaired"),
            })
        dominant = row.get("dominant_basin_id")
        require(dominant in basin_ids, "Invalid dominant basin reference.")
        used.add(level)
        result["levels"].append({
            "level": level, "status": status,
            "coverage_percent": coverage,
            "dominant_basin_id": dominant,
            "basins": sorted(selected, key=lambda b: b["basin_id"]),
        })
    require(bool(used), "No usable watershed levels.")
    if original_status == "complete":
        require(all(row["status"] == "complete" for row in result["levels"]),
                "Complete watershed has incomplete spatial coverage.")
    result["status"] = "available" if original_status == "complete" else "partial"
    result["levels"].sort(key=lambda x: x["level"])
    result["context_reference_ids"] = sorted(datasets[level][0] for level in used)
    result["dataset_provenance"] = [datasets[level][1] for level in sorted(used)]
    flags = data.get("quality_flags", [])
    require(isinstance(flags, list) and all(isinstance(x, str) for x in flags),
            "Invalid watershed quality flags.")
    result["quality_flags"] = sorted(set(flags))
    return result


def consolidate_water_context(profile, rainfall, lookup):
    """Compose descriptive evidence; full field water intelligence is partial."""
    sections = profile.section_map()
    watershed = watershed_context(sections["hydrology"])
    soil = static_context(sections["soil"], lookup)
    terrain = static_context(sections["terrain"], lookup)
    observation_ids = sorted(set(rainfall["observation_ids"])
                             | set(soil["observation_ids"])
                             | set(terrain["observation_ids"]))
    context_ids = watershed["context_reference_ids"]
    return {
        "analysis_version": ADAPTER_VERSION,
        "assessment_year": rainfall["assessment_year"],
        "analysis_status": "partial" if observation_ids or context_ids else "insufficient_data",
        "analysis_status_scope": "descriptive_water_context_only",
        "rainfall": rainfall,
        "watershed_context": watershed,
        "soil_context": soil,
        "terrain_context": terrain,
        "observation_ids": observation_ids,
        "observation_count": len(observation_ids),
        "context_reference_ids": context_ids,
        "context_reference_count": len(context_ids),
        **{flag: False for flag in (
            "water_availability_assessed", "irrigation_requirement_assessed",
            "water_balance_assessed", "groundwater_assessed", "drought_assessed",
            "flood_risk_assessed", "prediction_performed",
            "recommendation_generated", "external_acquisition_performed",
        )},
        "limitations": [
            "Water context is descriptive, not a field water balance or water supply estimate.",
            "Rainfall, soil and terrain estimates do not quantify root-zone storage or irrigation needs.",
            "Watershed references are dataset identifiers, not observation evidence links.",
            "No water demand, irrigation quantity, drought warning or flood forecast is generated.",
        ],
    }


def analyze_saved_water(session, stored_profile, year):
    """Read-only adapter; caller must authorize ownership and scope."""
    from app.models.environmental_observation import EnvironmentalObservation
    from app.services.geo_decision.climate_profile_adapter import extract_saved_climate
    from app.services.geo_decision.profile_adapter import restore_saved_profile

    require(session.in_transaction(), "Water analysis requires an active transaction.")
    profile = restore_saved_profile(session, stored_profile)
    require(type(year) is int and year <= profile.as_of.year,
            "Assessment year exceeds saved profile cutoff year.")
    extracted = extract_saved_climate(session, profile)
    rainfall = analyze_rainfall_distribution(
        year, extracted["batch_dates"], extracted["observations"]
    )
    with session.no_autoflush:
        report = consolidate_water_context(
            profile, rainfall,
            lambda key: session.get(EnvironmentalObservation, key),
        )
    return {
        **report,
        "profile_id": str(stored_profile.id),
        "profile_version": stored_profile.version,
        "field_boundary_id": str(profile.identity.field_boundary_id),
        "boundary_version": profile.identity.boundary_version,
        "profile_cutoff": profile.as_of.isoformat(),
        "rainfall_source_provenance": {
            "selected_batch_id": extracted["batch_id"],
            "timezone": extracted["timezone"],
            "sources": [item for item in extracted["sources"]
                        if item["model"] == "era5"],
        },
    }
