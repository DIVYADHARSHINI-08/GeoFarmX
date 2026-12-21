import { apiClient } from "./client";
import type { ProfileTarget } from "./profile";

export const cropCatalogue = {
  csv: { name: "Cassava", scientific: "Manihot esculenta", gaez: "CSV", id: 1420 },
  soy: { name: "Soybean", scientific: "Glycine max", gaez: "SOY", id: 1150 },
  alf: { name: "Alfalfa", scientific: "Medicago sativa", gaez: "ALF", id: 1428 },
} as const;

export type CropCode = keyof typeof cropCatalogue;
export type CropAnalysisStatus = "partial" | "insufficient_data";
export type RainfallStatus = "insufficient_data" | "within_optimal_range"
  | "within_absolute_range" | "outside_published_range";

export interface CropRun {
  id: string;
  profile_id: string;
  profile_version: number;
  field_boundary_id: string;
  crop_code: CropCode;
  gaez_crop_code: string;
  common_name: string;
  assessment_year: number;
  execution_status: "succeeded";
  analysis_status: CropAnalysisStatus;
  method_version: string;
  profile_cutoff: string;
  started_at: string;
  finished_at: string;
  result_id: string;
  evidence_count: number;
  report_sha256: string;
  overall_suitability: "not_assessed";
  prediction_performed: false;
  recommendation_generated: false;
}

export interface CropPage<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReferenceRange {
  absolute_min: number;
  optimal_min: number;
  optimal_max: number;
  absolute_max: number;
}

export interface RegionalScenario {
  source_code: "fao_gaez_v5";
  dataset_version: string;
  crop_code: string;
  reference_period: string;
  management: string;
  climate_model: string | null;
  scenario: string | null;
  suitability_index: number;
  valid_area_fraction: number;
  quality_status: "good" | "warning";
  observation_id: string;
  acquisition_id: string;
  payload_sha256: string;
  source_generation_pinned: true;
  full_source_checksum_verified: false;
  attribution: string | null;
  license_identifier: string | null;
}

export interface RainfallConstraint {
  constraint_version: string;
  requirements_version: string;
  crop_code: CropCode;
  gaez_crop_code: string;
  common_name: string;
  variable: "annual_rainfall";
  unit: "mm/year";
  status: RainfallStatus;
  annual_evidence: {
    year: number;
    period_start: string;
    period_end_exclusive: string;
    expected_days: number;
    valid_days: number;
    missing_days: number;
    coverage_fraction: number;
    annual_rainfall_mm: number | null;
    status: "available" | "insufficient_data";
  };
  reference: ReferenceRange & { source_url: string };
  analysis_scope: string;
  limitations: string[];
  suitability_score: null;
  decision_readiness_assessed: false;
  prediction_performed: false;
  recommendation_generated: false;
  evidence_provenance: {
    source_code: string | null;
    acquisition_id: string | null;
    timezone: string | null;
    observation_ids: string[];
    observation_count: number;
  };
}

export interface WithheldConstraint {
  variable: "temperature" | "soil_ph";
  unit: "degC" | "pH";
  status: "not_evaluated" | "insufficient_data";
  evaluated_value: null;
  available_observation_count: number;
  comparison_evidence_ids: string[];
  reference: ReferenceRange;
  limitation: string;
}

export interface CropReport {
  analysis_version: string;
  requirements_version: string;
  profile_id: string;
  profile_version: number;
  profile_cutoff: string;
  field_boundary_id: string;
  boundary_version: number;
  crop_id: string;
  crop_code: CropCode;
  gaez_crop_code: string;
  common_name: string;
  scientific_name: string;
  reference_source_url: string;
  assessment_year: number;
  analysis_status: CropAnalysisStatus;
  regional_context: {
    status: "available" | "insufficient_data";
    scenarios: RegionalScenario[];
    limitation: string;
  };
  constraints: {
    annual_rainfall: RainfallConstraint;
    temperature: WithheldConstraint;
    soil_ph: WithheldConstraint;
  };
  evaluated_constraint_count: number;
  registered_constraint_count: number;
  overall_suitability: "not_assessed";
  suitability_score: null;
  rank: null;
  actual_crop_inferred: false;
  prediction_performed: false;
  recommendation_generated: false;
  external_acquisition_performed: false;
  limitations: string[];
}

export interface CropDetail extends CropRun {
  report: CropReport;
}

export interface CropGeneration extends CropRun {
  actual_crop_inferred: false;
  external_acquisition_performed: false;
  previous_runs_preserved: true;
}

export interface CropEvidence {
  observation_id: string;
  acquisition_id: string;
  source_code: string;
  variable_code: string;
  evidence_type: string;
  quality_status: string;
  evidence_role: "supporting" | "limiting" | "contextual";
  explanation: string;
  value: number;
  unit: string;
  valid_from: string;
  valid_to: string;
}

export const cropAnalysisPath = (target: ProfileTarget) =>
  `/farms/${encodeURIComponent(target.farmId)}/fields/${encodeURIComponent(target.fieldId)}/location/intelligence/decisions/crop-analysis/runs`;

export async function getCropHistory(
  target: ProfileTarget, profileId: string, offset = 0, signal?: AbortSignal,
) {
  return (await apiClient.get<CropPage<CropRun>>(cropAnalysisPath(target), {
    params: { boundary_version: target.boundaryVersion, profile_id: profileId, limit: 20, offset },
    signal,
  })).data;
}

export async function getCropReport(target: ProfileTarget, runId: string, signal?: AbortSignal) {
  return (await apiClient.get<CropDetail>(
    `${cropAnalysisPath(target)}/${encodeURIComponent(runId)}`,
    { params: { boundary_version: target.boundaryVersion }, signal },
  )).data;
}

export async function getCropEvidence(
  target: ProfileTarget, runId: string, offset = 0, signal?: AbortSignal,
) {
  return (await apiClient.get<CropPage<CropEvidence>>(
    `${cropAnalysisPath(target)}/${encodeURIComponent(runId)}/evidence`,
    { params: { boundary_version: target.boundaryVersion, limit: 25, offset }, signal },
  )).data;
}

export async function generateCropAnalysis(
  target: ProfileTarget, profileId: string, crop: CropCode, year: number,
) {
  return (await apiClient.post<CropGeneration>(cropAnalysisPath(target), {
    profile_id: profileId,
    crop_code: crop,
    assessment_year: year,
    generation_confirmed: true,
  }, {
    params: { boundary_version: target.boundaryVersion },
    timeout: 120000,
  })).data;
}
