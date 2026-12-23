import { apiClient } from "./client";
import type { ProfileTarget } from "./profile";

export type ClimateStatus = "complete" | "partial" | "insufficient_data";
export type PeriodStatus = "complete" | "partial" | "no_data";
export const climateMetrics = {
  mean_temperature_c: ["Mean temperature", "degC"],
  minimum_temperature_c: ["Minimum temperature", "degC"],
  maximum_temperature_c: ["Maximum temperature", "degC"],
  total_rainfall_mm: ["Rainfall", "mm"],
  total_precipitation_mm: ["Precipitation", "mm"],
  total_solar_radiation_mj_m2: ["Solar radiation", "MJ/m2"],
  maximum_wind_speed_kmh: ["Maximum wind speed", "km/h"],
  rainy_days: ["Rainy days", "days"],
} as const;
export type MetricCode = keyof typeof climateMetrics;
export interface ClimateFlags {
  prediction_performed: false;
  recommendation_generated: false;
  external_acquisition_performed: false;
  climate_normal_assessed: false;
  trend_assessed: false;
}
export interface SeasonSummary {
  complete_periods: number;
  partial_periods: number;
  no_data_periods: number;
}
export interface ClimateRun extends ClimateFlags {
  id: string; profile_id: string; profile_version: number; field_boundary_id: string;
  boundary_version: number; assessment_year: number; execution_status: "succeeded";
  analysis_status: ClimateStatus; result_status: "available" | "insufficient_data";
  method_version: string; profile_cutoff: string; started_at: string; finished_at: string;
  result_id: string; evidence_count: number; seasonal_summary: SeasonSummary; report_sha256: string;
}
export interface ClimatePage<T> { items: T[]; total: number; limit: number; offset: number }
export interface ClimateMetric {
  value: number | null; unit: string; status: "complete" | "incomplete" | "no_data";
  model: string; source_variable: string; aggregation_method: string;
  expected_days: number; batch_calendar_days: number; valid_days: number; missing_days: number;
  coverage_fraction: number; observation_ids: string[];
}
export interface ClimatePeriod {
  label: string; period_type: "annual" | "monthly" | "seasonal";
  start_date: string; end_date: string; expected_days: number; batch_calendar_days: number;
  batch_calendar_coverage_fraction: number; status: PeriodStatus;
  metrics: Record<MetricCode, ClimateMetric>;
}
export interface ClimateSource {
  model: string; source_code: string; acquisition_id: string; provider: string;
  dataset_version: string | null; license_identifier: string | null; attribution: string | null;
  asset_sha256: string; original_payload_sha256: string; nominal_resolution_degrees: number;
  evidence_type: "reanalysis"; asset_bytes_verified: false;
}
export interface ClimateReport extends ClimateFlags {
  analysis_version: string; aggregation_version: string; adapter_version: string;
  profile_id: string; profile_version: number; field_boundary_id: string; boundary_version: number;
  profile_cutoff: string; assessment_year: number; analysis_status: ClimateStatus;
  annual: ClimatePeriod; monthly: ClimatePeriod[]; seasonal: ClimatePeriod[];
  seasonal_summary: SeasonSummary; rainy_day_threshold_mm: number;
  observation_ids: string[]; observation_count: number; annual_observation_ids: string[];
  annual_observation_count: number; seasonal_observation_count: number;
  analysis_status_scope: string; season_definition: string; season_year_convention: string;
  season_selection: string; limitations: string[];
  source_provenance: { selected_batch_id: string | null; timezone: string | null;
    batch_start_date: string | null; batch_end_date: string | null; sources: ClimateSource[] };
}
export interface ClimateDetail extends ClimateRun { report: ClimateReport }
export interface ClimateGeneration extends ClimateRun { previous_runs_preserved: true }
export interface ClimateEvidence {
  observation_id: string; acquisition_id: string; source_code: string; variable_code: string;
  model: string; local_date: string; evidence_type: "reanalysis"; quality_status: string;
  evidence_role: string; explanation: string; value: number; unit: string;
  valid_from: string; valid_to: string;
}
export const climateAnalysisPath = (target: ProfileTarget) =>
  `/farms/${encodeURIComponent(target.farmId)}/fields/${encodeURIComponent(target.fieldId)}/location/intelligence/decisions/climate-analysis/runs`;
export async function getClimateHistory(target: ProfileTarget, profileId: string, offset = 0, signal?: AbortSignal) {
  return (await apiClient.get<ClimatePage<ClimateRun>>(climateAnalysisPath(target), {
    params: { boundary_version: target.boundaryVersion, profile_id: profileId, limit: 20, offset }, signal,
  })).data;
}
export async function getClimateReport(target: ProfileTarget, runId: string, signal?: AbortSignal) {
  return (await apiClient.get<ClimateDetail>(`${climateAnalysisPath(target)}/${encodeURIComponent(runId)}`, {
    params: { boundary_version: target.boundaryVersion }, signal,
  })).data;
}
export async function getClimateEvidence(target: ProfileTarget, runId: string, offset = 0, signal?: AbortSignal) {
  return (await apiClient.get<ClimatePage<ClimateEvidence>>(`${climateAnalysisPath(target)}/${encodeURIComponent(runId)}/evidence`, {
    params: { boundary_version: target.boundaryVersion, limit: 25, offset }, signal,
  })).data;
}
export async function generateClimateAnalysis(target: ProfileTarget, profileId: string, year: number) {
  return (await apiClient.post<ClimateGeneration>(climateAnalysisPath(target), {
    profile_id: profileId, assessment_year: year, generation_confirmed: true,
  }, { params: { boundary_version: target.boundaryVersion }, timeout: 120000 })).data;
}
