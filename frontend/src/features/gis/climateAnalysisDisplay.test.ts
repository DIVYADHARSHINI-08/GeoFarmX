import { describe, expect, it } from "vitest";
import { climateMetrics } from "../../api/climateAnalysis";
import type { ClimateDetail, ClimatePeriod, ClimateRun, ClimateMetric } from "../../api/climateAnalysis";
import { climateNumber, cutoffYear, matchesClimateDetail, matchesClimateGeneration, matchesClimateHistory, matchesClimateEvidence, metricCodes, validClimateYear, validMetric, validPeriod } from "./climateAnalysisDisplay";
const target = { farmId:"farm", fieldId:"field", boundaryId:"boundary", boundaryVersion:1 };
const profile = { id:"profile", version:2, as_of:"2026-12-19T00:00:00Z" };
const flags = { prediction_performed:false, recommendation_generated:false, external_acquisition_performed:false, climate_normal_assessed:false, trend_assessed:false } as const;
const header: ClimateRun = {
  ...flags,id:"run",result_id:"result",profile_id:profile.id,profile_version:2,field_boundary_id:"boundary",
  boundary_version:1,assessment_year:2025,execution_status:"succeeded",analysis_status:"insufficient_data",
  result_status:"insufficient_data",method_version:"climate_reference_analysis_v2",profile_cutoff:profile.as_of,
  started_at:profile.as_of,finished_at:profile.as_of,evidence_count:0,report_sha256:"a".repeat(64),
  seasonal_summary:{complete_periods:0,partial_periods:0,no_data_periods:5},
};
function period(label:string, period_type:ClimatePeriod["period_type"], start_date:string,end_date:string):ClimatePeriod {
  const n=(Date.parse(end_date)-Date.parse(start_date))/86400000+1;
  const metrics = {} as ClimatePeriod["metrics"];
  for (const c of metricCodes) {
    metrics[c] = {
      value: null,
      unit: climateMetrics[c][1],
      status: "no_data",
      model: "era5",
      source_variable: "test",
      aggregation_method: "sum",
      expected_days: n,
      batch_calendar_days: 0,
      valid_days: 0,
      missing_days: n,
      coverage_fraction: 0,
      observation_ids: [],
    };
  }
  return {label,period_type,start_date,end_date,expected_days:n,batch_calendar_days:0,batch_calendar_coverage_fraction:0,status:"no_data",metrics};
}
function detail():ClimateDetail {
  return {...header,report:{...flags,analysis_version:header.method_version,aggregation_version:"v1",adapter_version:"v1",
    profile_id:profile.id,profile_version:2,field_boundary_id:"boundary",boundary_version:1,profile_cutoff:profile.as_of,
    assessment_year:2025,analysis_status:"insufficient_data",annual:period("2025","annual","2025-01-01","2025-12-31"),
    monthly:Array.from({length:12},(_,i)=>{const label=`2025-${String(i+1).padStart(2,"0")}`;return period(label,"monthly",label+"-01",new Date(Date.UTC(2025,i+1,0)).toISOString().slice(0,10));}),
    seasonal:[period("2025-DJF","seasonal","2024-12-01","2025-02-28"),period("2025-MAM","seasonal","2025-03-01","2025-05-31"),period("2025-JJA","seasonal","2025-06-01","2025-08-31"),period("2025-SON","seasonal","2025-09-01","2025-11-30"),period("2026-DJF","seasonal","2025-12-01","2026-02-28")],
    seasonal_summary:{...header.seasonal_summary},rainy_day_threshold_mm:1,observation_ids:[],observation_count:0,annual_observation_ids:[],annual_observation_count:0,seasonal_observation_count:0,
    analysis_status_scope:"calendar_year",season_definition:"meteorological_three_month_seasons",season_year_convention:"DJF_label_is_ending_year",season_selection:"all_seasons_intersecting_assessment_year",limitations:["Historical estimates."],source_provenance:{selected_batch_id:null,timezone:null,batch_start_date:null,batch_end_date:null,sources:[]}}};
}
describe("Climate report presentation and integrity",()=>{
  it("preserves zeros and distinguishes missing values",()=>{expect(climateNumber(0)).toBe("0");expect(climateNumber(null)).toBe("Unavailable");expect(climateNumber(NaN)).toBe("Unavailable");});
  it("uses saved cutoff and strict accepted year",()=>{expect(cutoffYear(profile.as_of)).toBe(2026);expect(validClimateYear(1950,profile.as_of)).toBe(true);expect(validClimateYear(1949,profile.as_of)).toBe(false);expect(validClimateYear(2027,profile.as_of)).toBe(false);expect(validClimateYear("2025",profile.as_of)).toBe(false);});
  it("accepts no-data report without fabricating results",()=>expect(matchesClimateDetail(detail(),header,target,profile)).toBe(true));
  it("rejects missing month",()=>{const d=detail();d.report.monthly.pop();expect(matchesClimateDetail(d,header,target,profile)).toBe(false);});
  it("rejects wrong season label",()=>{const d=detail();d.report.seasonal[4].label="2025-DJF";expect(matchesClimateDetail(d,header,target,profile)).toBe(false);});
  it("rejects inconsistent season counts",()=>{const d=detail();d.report.seasonal_summary.no_data_periods=4;expect(matchesClimateDetail(d,header,target,profile)).toBe(false);});
  it("rejects unconfirmed numerical value",()=>{const d=detail();d.report.annual.metrics.total_rainfall_mm.value=0;expect(matchesClimateDetail(d,header,target,profile)).toBe(false);});
  it("rejects wrong unit",()=>{const p=detail().report.annual;p.metrics.total_rainfall_mm.unit="cm";expect(validPeriod(p)).toBe(false);});
  it("accepts true zero with full coverage",()=>{const p=period("2025","annual","2025-01-01","2025-01-01");p.batch_calendar_days=1;p.batch_calendar_coverage_fraction=1;const m:ClimateMetric={...p.metrics.total_rainfall_mm,value:0,status:"complete",valid_days:1,batch_calendar_days:1,missing_days:0,coverage_fraction:1,observation_ids:["obs"]};expect(validMetric(m,"total_rainfall_mm",p)).toBe(true);});
  it("rejects cross-profile history",()=>expect(matchesClimateHistory({items:[{...header,profile_id:"other"}],total:1,offset:0,limit:20},target,profile,0)).toBe(false));
  it("accepts scoped history",()=>expect(matchesClimateHistory({items:[header],total:1,offset:0,limit:20},target,profile,0)).toBe(true));
  it("rejects duplicate history",()=>expect(matchesClimateHistory({items:[header,header],total:2,offset:0,limit:20},target,profile,0)).toBe(false));
  it("rejects boundary mismatch",()=>expect(matchesClimateDetail(detail(),header,{...target,boundaryVersion:2},profile)).toBe(false));
  it("rejects changed report digest",()=>expect(matchesClimateDetail({...detail(),report_sha256:"b".repeat(64)},header,target,profile)).toBe(false));
  it("accepts explicit generation response",()=>expect(matchesClimateGeneration({...header,previous_runs_preserved:true},target,profile,2025)).toBe(true));
  it("rejects generation for another year",()=>expect(matchesClimateGeneration({...header,previous_runs_preserved:true},target,profile,2024)).toBe(false));
  it("accepts empty evidence page",()=>expect(matchesClimateEvidence({items:[],total:0,offset:0,limit:25},detail(),0)).toBe(true));
  it("rejects unexpected evidence total",()=>expect(matchesClimateEvidence({items:[],total:1,offset:0,limit:25},detail(),0)).toBe(false));
});
