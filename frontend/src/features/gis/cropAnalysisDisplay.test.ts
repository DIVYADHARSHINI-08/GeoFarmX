import { describe, expect, it } from "vitest";
import type { CropDetail, CropEvidence, CropGeneration, CropPage } from "../../api/cropAnalysis";
import type { ProfileTarget } from "../../api/profile";
import {
  cropNumber, cropReferenceUrl, cutoffYear, isCropCode, matchesCropDetail, matchesCropEvidence,
  matchesCropGeneration, matchesCropHistory, matchesCropRun, validAssessmentYear, validReference,
} from "./cropAnalysisDisplay";

const target: ProfileTarget = { farmId: "f", fieldId: "field", boundaryId: "b", boundaryVersion: 1 };
const profile = { id: "p", version: 2, as_of: "2026-12-19T02:55:25+05:30" };
const hash = "a".repeat(64);
const ref = { absolute_min: 500, optimal_min: 1000, optimal_max: 1500, absolute_max: 5000 };
const source = cropReferenceUrl("csv");

function fixture(): CropDetail {
  return {
    id: "run", profile_id: "p", profile_version: 2, field_boundary_id: "b",
    crop_code: "csv", gaez_crop_code: "CSV", common_name: "Cassava", assessment_year: 2025,
    execution_status: "succeeded", analysis_status: "partial", method_version: "crop_analysis_v1",
    profile_cutoff: profile.as_of, started_at: "2026-12-20T12:00:00Z",
    finished_at: "2026-12-20T12:00:01Z", result_id: "res", evidence_count: 1,
    report_sha256: hash, overall_suitability: "not_assessed",
    prediction_performed: false, recommendation_generated: false,
    report: {
      analysis_version: "crop_analysis_v1", requirements_version: "ecocrop_reference_v1",
      profile_id: "p", profile_version: 2, profile_cutoff: profile.as_of, field_boundary_id: "b",
      boundary_version: 1, crop_id: "crop", crop_code: "csv", gaez_crop_code: "CSV", common_name: "Cassava",
      scientific_name: "Manihot esculenta", reference_source_url: source, assessment_year: 2025,
      analysis_status: "partial", regional_context: {
        status: "available", limitation: "Historical regional context", scenarios: [{
          source_code: "fao_gaez_v5", dataset_version: "5", crop_code: "CSV", reference_period: "2001-2020",
          management: "rainfed_low_input", climate_model: "AgERA5", scenario: "baseline",
          suitability_index: 72.58, valid_area_fraction: 1, quality_status: "warning",
          observation_id: "gaez-obs", acquisition_id: "gaez-acq", payload_sha256: hash,
          source_generation_pinned: true, full_source_checksum_verified: false,
          attribution: "FAO / IIASA", license_identifier: "CC-BY-4.0",
        }],
      },
      constraints: {
        annual_rainfall: {
          constraint_version: "crop_constraints_v1", requirements_version: "ecocrop_reference_v1",
          crop_code: "csv", gaez_crop_code: "CSV", common_name: "Cassava",
          variable: "annual_rainfall", unit: "mm/year", status: "insufficient_data",
          annual_evidence: {
            year: 2025, period_start: "2025-01-01", period_end_exclusive: "2026-01-01",
            expected_days: 365, valid_days: 0, missing_days: 365, coverage_fraction: 0,
            annual_rainfall_mm: null, status: "insufficient_data",
          },
          reference: { ...ref, source_url: source }, analysis_scope: "Annual rainfall",
          limitations: ["Not crop water supply"], suitability_score: null,
          decision_readiness_assessed: false, prediction_performed: false, recommendation_generated: false,
          evidence_provenance: {
            source_code: null, acquisition_id: null, timezone: null, observation_ids: [], observation_count: 0,
          },
        },
        temperature: {
          variable: "temperature", unit: "degC", status: "not_evaluated",
          available_observation_count: 365, evaluated_value: null, comparison_evidence_ids: [],
          reference: { absolute_min: 10, optimal_min: 20, optimal_max: 29, absolute_max: 35 },
          limitation: "Growing-condition statistic not established",
        },
        soil_ph: {
          variable: "soil_ph", unit: "pH", status: "insufficient_data",
          available_observation_count: 0, evaluated_value: null, comparison_evidence_ids: [],
          reference: { absolute_min: 4, optimal_min: 5.5, optimal_max: 8, absolute_max: 9 },
          limitation: "No compatible observation",
        },
      },
      evaluated_constraint_count: 0, registered_constraint_count: 3, overall_suitability: "not_assessed",
      suitability_score: null, rank: null, actual_crop_inferred: false, prediction_performed: false,
      recommendation_generated: false, external_acquisition_performed: false,
      limitations: ["Not a crop recommendation"],
    },
  };
}

function completeRainfall(d: CropDetail, value: number) {
  const r = d.report.constraints.annual_rainfall;
  Object.assign(r.annual_evidence, {
    valid_days: 365, missing_days: 0, coverage_fraction: 1, annual_rainfall_mm: value, status: "available",
  });
  Object.assign(r.evidence_provenance, {
    source_code: "open_meteo_era5_daily", acquisition_id: "rain-acq", timezone: "Asia/Kolkata",
    observation_ids: Array.from({ length: 365 }, (_, i) => `rain-${i}`), observation_count: 365,
  });
  r.status = value >= 1000 && value <= 1500 ? "within_optimal_range" :
    value >= 500 && value <= 5000 ? "within_absolute_range" : "outside_published_range";
  d.report.evaluated_constraint_count = 1;
  d.evidence_count += 365;
  return d;
}

function verify(d: CropDetail) { return matchesCropDetail(d, d, target, profile); }
function evidence(): CropPage<CropEvidence> {
  return { total: 1, offset: 0, limit: 25, items: [{
    observation_id: "gaez-obs", acquisition_id: "gaez-acq", source_code: "fao_gaez_v5",
    variable_code: "gaez_suitability_index", evidence_type: "derived_indicator",
    quality_status: "warning", evidence_role: "contextual", explanation: "Regional context",
    value: 72.58, unit: "1", valid_from: "2001-01-01T00:00:00Z", valid_to: "2020-12-31T00:00:00Z",
  }] };
}

describe("Crop analysis display contracts", () => {
  it("accepts only the three registered crop codes", () => {
    expect(["csv", "soy", "alf"].every(isCropCode)).toBe(true);
    expect(isCropCode("rice")).toBe(false);
    expect(isCropCode("constructor")).toBe(false);
  });
  it("uses the saved local cutoff year", () => {
    expect(cutoffYear("2026-01-01T00:15:00+05:30")).toBe(2026);
    expect(validAssessmentYear(2026, profile.as_of)).toBe(true);
    expect(validAssessmentYear(2027, profile.as_of)).toBe(false);
    expect(validAssessmentYear("2025", profile.as_of)).toBe(false);
    expect(validAssessmentYear(2025.5, profile.as_of)).toBe(false);
  });
  it("rejects invalid reference ranges", () => {
    expect(validReference(ref)).toBe(true);
    expect(validReference({ ...ref, optimal_max: 0 })).toBe(false);
    expect(validReference({ ...ref, optimal_max: Infinity })).toBe(false);
  });
  it("accepts regional-only evidence without inventing rainfall", () => expect(verify(fixture())).toBe(true));
  it("preserves legitimate zero regional suitability", () => {
    const d = fixture(); d.report.regional_context.scenarios[0].suitability_index = 0;
    expect(verify(d)).toBe(true);
    expect(cropNumber(0)).toBe("0");
    expect(cropNumber(null)).toBe("Unavailable");
  });
  it("accepts a complete annual total of 975.6 mm", () => expect(verify(completeRainfall(fixture(), 975.6))).toBe(true));
  it("preserves zero annual rainfall", () => expect(verify(completeRainfall(fixture(), 0))).toBe(true));
  it("accepts complete optimal-range reference evidence", () => expect(verify(completeRainfall(fixture(), 1000))).toBe(true));
  it("rejects annual totals for incomplete years", () => {
    const d = fixture(); d.report.constraints.annual_rainfall.annual_evidence.annual_rainfall_mm = 0;
    expect(verify(d)).toBe(false);
  });
  it("rejects wrong rainfall coverage", () => {
    const d = fixture(); d.report.constraints.annual_rainfall.annual_evidence.coverage_fraction = 1;
    expect(verify(d)).toBe(false);
  });
  it("rejects false optimal-range classifications", () => {
    const d = completeRainfall(fixture(), 975.6);
    d.report.constraints.annual_rainfall.status = "within_optimal_range";
    expect(verify(d)).toBe(false);
  });
  it("withholds low regional coverage", () => {
    const d = fixture(); d.report.regional_context.scenarios[0].valid_area_fraction = 0.5;
    expect(verify(d)).toBe(false);
  });
  it("rejects duplicate observation identities", () => {
    const d = completeRainfall(fixture(), 1000);
    d.report.constraints.annual_rainfall.evidence_provenance.observation_ids[0] = "gaez-obs";
    expect(verify(d)).toBe(false);
  });
  it("checks evidence totals", () => {
    const d = fixture(); d.evidence_count = 2;
    expect(verify(d)).toBe(false);
  });
  it("withholds unevaluated temperature and soil pH", () => {
    const d = fixture();
    Object.assign(d.report.constraints.temperature, { evaluated_value: 25 });
    expect(verify(d)).toBe(false);
    const p = fixture();
    Object.assign(p.report.constraints.soil_ph, { evaluated_value: 7 });
    expect(verify(p)).toBe(false);
  });
  it("rejects score, ranking and unsupported claims", () => {
    for (const change of [{ suitability_score: 90 }, { rank: 1 }, { recommendation_generated: true },
      { prediction_performed: true }, { overall_suitability: "suitable" }, { actual_crop_inferred: true },
      { external_acquisition_performed: true }]) {
      const d = fixture(); Object.assign(d.report, change); expect(verify(d)).toBe(false);
    }
  });
  it("rejects an unverified source URL", () => {
    const d = fixture(); d.report.reference_source_url = "https://example.com";
    expect(verify(d)).toBe(false);
  });
  it("accepts an empty scientific report", () => {
    const d = fixture(); d.report.regional_context.scenarios = []; d.report.regional_context.status = "insufficient_data";
    d.analysis_status = d.report.analysis_status = "insufficient_data"; d.evidence_count = 0;
    expect(verify(d)).toBe(true);
  });
  it("rejects cross-profile and cross-boundary results", () => {
    const d = fixture(); d.report.boundary_version = 2;
    expect(verify(d)).toBe(false);
    expect(matchesCropRun(fixture(), { ...target, boundaryId: "other" }, profile)).toBe(false);
  });
  it("rejects detail digest mismatch", () => {
    const d = fixture();
    expect(matchesCropDetail(d, { ...d, report_sha256: "b".repeat(64) }, target, profile)).toBe(false);
  });
  it("checks history pagination and duplicate runs", () => {
    const d = fixture(); const page = { limit: 20, total: 1, offset: 0, items: [d] };
    expect(matchesCropHistory(page, target, profile, 0)).toBe(true);
    expect(matchesCropHistory({ ...page, total: 2, items: [d, d] }, target, profile, 0)).toBe(false);
    expect(matchesCropHistory(page, target, profile, 20)).toBe(false);
  });
  it("verifies generation flags and exact requested crop/year", () => {
    const d: CropGeneration = { ...fixture(), actual_crop_inferred: false, external_acquisition_performed: false, previous_runs_preserved: true };
    expect(matchesCropGeneration(d, target, profile, "csv", 2025)).toBe(true);
    expect(matchesCropGeneration(d, target, profile, "soy", 2025)).toBe(false);
    expect(matchesCropGeneration(d, target, profile, "csv", 2024)).toBe(false);
    expect(matchesCropGeneration({ ...d, previous_runs_preserved: false } as unknown as CropGeneration, target, profile, "csv", 2025)).toBe(false);
  });
  it("validates contextual GAEZ evidence", () => expect(matchesCropEvidence(evidence(), fixture(), 0)).toBe(true));
  it("rejects evidence from wrong acquisition, role or value", () => {
    for (const change of [{ acquisition_id: "other" }, { evidence_role: "supporting" }, { value: 50 }]) {
      const page = evidence(); Object.assign(page.items[0], change);
      expect(matchesCropEvidence(page, fixture(), 0)).toBe(false);
    }
  });
  it("accepts rainfall evidence with its expected provenance and role", () => {
    const d = completeRainfall(fixture(), 975.6);
    const item: CropEvidence = {
      ...evidence().items[0], observation_id: "rain-0", acquisition_id: "rain-acq", source_code: "open_meteo_era5_daily",
      variable_code: "rain_sum", unit: "mm", value: 0, evidence_role: "supporting",
    };
    const page: CropPage<CropEvidence> = {
      total: d.evidence_count, limit: 25, offset: 0,
      items: Array.from({ length: 25 }, (_, i) => ({ ...item, observation_id: `rain-${i}` })),
    };
    expect(matchesCropEvidence(page, d, 0)).toBe(true);
    page.items[0].evidence_role = "limiting";
    expect(matchesCropEvidence(page, d, 0)).toBe(false);
  });
  it("rejects malformed data without throwing", () => {
    expect(matchesCropRun(null as unknown as CropDetail, target, profile)).toBe(false);
    const d = fixture(); Object.assign(d.report, { constraints: null });
    expect(verify(d)).toBe(false);
  });
});
