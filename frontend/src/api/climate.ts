import { apiClient } from "./client";

export interface ClimateTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export type ClimateTimezone =
  | "Asia/Kolkata"
  | "UTC";

export type ClimateModel =
  | "era5"
  | "era5_land";

export type ClimateDataStatus =
  | "complete"
  | "partial"
  | "no_data";

export type ClimateMetricKey =
  | "mean_temperature_c"
  | "minimum_temperature_c"
  | "maximum_temperature_c"
  | "total_rainfall_mm"
  | "total_precipitation_mm"
  | "total_solar_radiation_mj_m2"
  | "maximum_wind_speed_kmh"
  | "rainy_days";

export interface ClimateAcquisitionRequest {
  start_date: string;
  end_date: string;
  timezone: ClimateTimezone;
  provider_coordinate_sharing_confirmed: true;
  refresh?: boolean;
}

export interface ClimateSource {
  acquisition_id: string;
  source_code: string;
  model: ClimateModel;
  provider: string;
  dataset_version: string | null;
  license_identifier: string | null;
  attribution: string | null;
  nominal_resolution_degrees: number;
  evidence_type: string;
  spatial_support: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  asset_sha256: string | null;
  error_code: string | null;
}

export interface ClimateBatch {
  batch_id: string;
  field_boundary_id: string;
  boundary_version: number;
  start_date: string;
  end_date: string;
  timezone: ClimateTimezone;
  status:
    | "available"
    | "no_data"
    | "failed"
    | "pending";
  sources: ClimateSource[];
  limitations: string[];
}

export interface ClimateMetric {
  value: number | null;
  unit: string;
  status:
    | "complete"
    | "incomplete"
    | "no_data";
  model: ClimateModel;
  source_variable: string;
  aggregation_method: string;
  expected_days: number;
  acquired_days: number;
  valid_days: number;
  missing_days: number;
  coverage_fraction: number;
}

export interface ClimatePeriod {
  label: string;
  period_type:
    | "monthly"
    | "seasonal"
    | "annual";
  start_date: string;
  end_date: string;
  expected_days: number;
  acquired_days: number;
  calendar_coverage_fraction: number;
  status: ClimateDataStatus;
  metrics: Record<
    ClimateMetricKey,
    ClimateMetric
  >;
}

export interface ClimateSummary {
  batch: ClimateBatch;
  status: ClimateDataStatus;
  observation_count: number;
  valid_observation_count: number;
  missing_observation_count: number;
  processing_version: string;
  start_date: string;
  end_date: string;
  timezone: ClimateTimezone;
  daily_record_count: number;
  rainy_day_threshold_mm: number;
  season_definition: string;
  completeness_policy: string;
  monthly: ClimatePeriod[];
  seasonal: ClimatePeriod[];
  annual: ClimatePeriod[];
  source_provenance: Record<
    ClimateModel,
    {
      model: ClimateModel;
      nominal_resolution_degrees: number;
      payload_sha256: string;
      evidence_type: string;
    }
  >;
  quality_flags: string[];
  limitations: string[];
}

export interface ClimateDailyRecord {
  date: string;
  values: Record<string, number | null>;
}

export interface ClimateObservations {
  batch: ClimateBatch;
  status: ClimateDataStatus;
  daily_record_count: number;
  observation_count: number;
  valid_observation_count: number;
  missing_observation_count: number;
  variable_metadata: Record<
    string,
    {
      model: ClimateModel;
      source_code: string;
      native_unit: string;
      unit: string;
      evidence_type: string;
      spatial_support: string;
      nominal_resolution_degrees: number;
    }
  >;
  daily_records: ClimateDailyRecord[];
}

function endpoint(
  target: ClimateTarget,
): string {
  return (
    `/farms/${encodeURIComponent(target.farmId)}` +
    `/fields/${encodeURIComponent(target.fieldId)}` +
    "/location/intelligence/climate/acquisitions"
  );
}

export async function getClimateAcquisitions(
  target: ClimateTarget,
  signal?: AbortSignal,
): Promise<ClimateBatch[]> {
  const response = await apiClient.get<ClimateBatch[]>(
    endpoint(target),
    {
      params: {
        boundary_version: target.boundaryVersion,
        limit: 50,
      },
      signal,
    },
  );

  return response.data;
}

export async function acquireHistoricalClimate(
  target: ClimateTarget,
  request: ClimateAcquisitionRequest,
  signal?: AbortSignal,
): Promise<ClimateBatch> {
  const response = await apiClient.post<ClimateBatch>(
    endpoint(target),
    request,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      timeout: 240000,
      signal,
    },
  );

  return response.data;
}

export async function getClimateSummary(
  target: ClimateTarget,
  batchId: string,
  signal?: AbortSignal,
): Promise<ClimateSummary> {
  const response = await apiClient.get<ClimateSummary>(
    `${endpoint(target)}/${encodeURIComponent(batchId)}/summary`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}

export async function getClimateObservations(
  target: ClimateTarget,
  batchId: string,
  signal?: AbortSignal,
): Promise<ClimateObservations> {
  const response = await apiClient.get<ClimateObservations>(
    `${endpoint(target)}/${encodeURIComponent(batchId)}/observations`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}
