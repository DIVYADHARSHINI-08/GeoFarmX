"""Water context assembly, provenance, missing values and evidence integrity."""
from types import SimpleNamespace as NS
from uuid import UUID
import json

import pytest

from app.services.geo_decision.water_analysis import (
    WaterAnalysisError, analyze_rainfall_distribution,
)
from app.services.geo_decision.water_profile_adapter import (
    static_context, watershed_context, consolidate_water_context,
)


def uid(n):
    return UUID(int=n)


def section(name, status="no_data", data=None, observations=(), references=()):
    return NS(name=name, status=status, data=data or {},
              observations=list(observations), context_references=list(references),
              limitations=["Saved snapshot limitations."])


def static_fixture(name="soil", variable="clay", value=20):
    source = "soilgrids_global" if name == "soil" else "copernicus_dem_glo30"
    ref = NS(observation_id=uid(1), acquisition_id=uid(2), field_boundary_id=uid(3),
             disposition="usable", value_status="present", quality_status="warning",
             variable_code=variable, source_code=source, temporal_kind="static",
             unit="g/kg", evidence_type="model_prediction", spatial_support="grid_cell")
    metadata = {"depth": "0-5cm", "depth_top_cm": 0, "depth_bottom_cm": 5}
    item = {"value": value, "unit": ref.unit, "disposition": ref.disposition,
            "observation_id": str(ref.observation_id), "quality_status": ref.quality_status,
            "evidence_type": ref.evidence_type, "spatial_support": ref.spatial_support,
            "processing_version": "test", "metadata": metadata.copy()}
    raw = NS(id=ref.observation_id, acquisition_id=ref.acquisition_id,
             field_boundary_id=ref.field_boundary_id, variable_code_snapshot=variable,
             data_kind="numeric", value_status="present", quality_status="warning",
             temporal_kind="static", evidence_type=ref.evidence_type, unit=ref.unit,
             spatial_support=ref.spatial_support, numeric_value=value,
             processing_version="test", processing_metadata=metadata.copy(),
             spatial_resolution_m=250, quality_flags=["model_prediction"],
             uncertainty_note="Not a measurement.")
    return section(name, "partial", {
        "selected_acquisition_id": str(ref.acquisition_id),
        "indicators": {variable: item},
    }, [ref]), raw


def watershed_fixture():
    datasets, refs, levels = [], [], []
    for level in (6,8):
        key = uid(level)
        refs.append(NS(reference_type="hydrological_dataset", reference_id=key,
                       source_code="hydrobasins_global", dataset_version="v1",
                       checksum_sha256="a"*64, attribution="Test source",
                       license_identifier="Test license"))
        datasets.append({"dataset_id":str(key),"basin_level":level,
                         "dataset_version":"v1","archive_sha256":"a"*64,
                         "attribution":"Test source","license_name":"Test license"})
        levels.append({"level":level,"status":"complete","basin_count":1,
                       "combined_coverage_percent":100,
                       "dominant_basin_id":str(level),
                       "basins":[{"level":level,"basin_id":str(level),
                                  "pfaf_id":str(level),"dataset_id":str(key),
                                  "intersection_area_m2":100,
                                  "field_coverage_percent":100,
                                  "geometry_repaired":False}]})
    return section("hydrology","available",{
        "status":"complete","source_code":"hydrobasins_global",
        "levels":levels,"dataset_provenance":datasets,"quality_flags":[],
    },references=refs)


def test_missing_static():
    result = static_context(section("soil"), lambda _: None)
    assert result["status"] == "insufficient_data"
    assert all(x["value"] is None for x in result["indicators"].values())


def test_static_match_preserves_provenance():
    s, raw = static_fixture()
    result=static_context(s,lambda _:raw)
    assert result["status"] == "partial"
    assert result["indicators"]["clay"]["value"] == 20
    assert result["indicators"]["clay"]["unit"] == "g/kg"
    assert result["indicators"]["clay"]["metadata"]["depth"] == "0-5cm"
    assert result["observation_ids"] == [str(uid(1))]


def test_zero_static():
    s,raw=static_fixture(value=0)
    assert static_context(s,lambda _:raw)["indicators"]["clay"]["value"]==0


def test_reference_only_not_used():
    s,raw=static_fixture()
    s.data["indicators"]["clay"]["disposition"]="reference_only"
    assert static_context(s,lambda _:raw)["observation_ids"]==[]


@pytest.mark.parametrize("field,value", [
    ("numeric_value",21), ("field_boundary_id",uid(99)),
    ("acquisition_id",uid(99)), ("unit","percent"),
    ("quality_status","poor"), ("variable_code_snapshot","sand"),
])
def test_raw_mismatch(field,value):
    s,raw=static_fixture()
    setattr(raw,field,value)
    with pytest.raises(WaterAnalysisError):
        static_context(s,lambda _:raw)


def test_missing_raw_rejected():
    s,_=static_fixture()
    with pytest.raises(WaterAnalysisError):
        static_context(s,lambda _:None)


def test_static_metadata_mismatch():
    s,raw=static_fixture()
    raw.processing_metadata["depth_bottom_cm"]=10
    with pytest.raises(WaterAnalysisError):
        static_context(s,lambda _:raw)


def test_complete_watershed():
    r=watershed_context(watershed_fixture())
    assert r["status"]=="available"
    assert [x["level"] for x in r["levels"]]==[6,8]
    assert len(r["context_reference_ids"])==2
    assert r["levels"][0]["coverage_percent"]==100


def test_inconsistent_watershed_withheld():
    s=watershed_fixture()
    s.status="partial"
    s.data["status"]="inconsistent"
    r=watershed_context(s)
    assert r["status"]=="insufficient_data" and not r["levels"]


def test_no_watershed():
    assert watershed_context(section("hydrology"))["context_reference_ids"]==[]


def test_context_dataset_checksum_mismatch():
    s=watershed_fixture()
    s.data["dataset_provenance"][0]["archive_sha256"]="b"*64
    with pytest.raises(WaterAnalysisError):
        watershed_context(s)


def test_basin_dataset_mismatch():
    s=watershed_fixture()
    s.data["levels"][0]["basins"][0]["dataset_id"]=str(uid(8))
    with pytest.raises(WaterAnalysisError):
        watershed_context(s)


def test_invalid_coverage():
    s=watershed_fixture()
    s.data["levels"][0]["combined_coverage_percent"]=101
    with pytest.raises(WaterAnalysisError):
        watershed_context(s)


def test_partial_coverage_keeps_only_usable_dataset():
    s=watershed_fixture()
    s.status="partial"
    s.data["status"]="partial"
    row=s.data["levels"][1]
    row.update(status="no_data",basin_count=0,basins=[],dominant_basin_id=None)
    r=watershed_context(s)
    assert r["status"]=="partial"
    assert r["context_reference_ids"]==[str(uid(6))]
    assert r["levels"][1]["coverage_percent"] is None


def test_separate_context_and_observation_identities():
    s,raw=static_fixture()
    p=NS(section_map=lambda:{"soil":s,"terrain":section("terrain"),
                             "hydrology":watershed_fixture()})
    rain=analyze_rainfall_distribution(2025,[],[])
    r=consolidate_water_context(p,rain,lambda _:raw)
    assert r["analysis_status"]=="partial"
    assert r["observation_count"]==1
    assert r["context_reference_count"]==2
    assert r["irrigation_requirement_assessed"] is False
    assert r["rainfall"]["analysis_status"]=="insufficient_data"
    json.dumps(r,allow_nan=False)


def test_empty_context_is_insufficient():
    p=NS(section_map=lambda:{name:section(name)
                             for name in ("soil","terrain","hydrology")})
    r=consolidate_water_context(p,analyze_rainfall_distribution(2025,[],[]),lambda _:None)
    assert r["analysis_status"]=="insufficient_data"
    assert r["observation_count"]==0 and r["context_reference_count"]==0


def test_deterministic_context():
    p=NS(section_map=lambda:{"soil":section("soil"),"terrain":section("terrain"),
                             "hydrology":watershed_fixture()})
    rainfall=analyze_rainfall_distribution(2025,[],[])
    assert consolidate_water_context(p,rainfall,lambda _:None)==consolidate_water_context(p,rainfall,lambda _:None)
