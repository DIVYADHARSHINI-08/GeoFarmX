import { apiClient } from "./client";

export const SOIL_DEPTHS = [
  "0-5cm",
  "5-15cm",
  "15-30cm",
  "30-60cm",
  "60-100cm",
  "100-200cm",
] as const;

export type SoilDepth = (typeof SOIL_DEPTHS)[number];

export interface SoilTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export interface SoilAcquisition {
  id: string;
  field_boundary_id: string;
  source_code_snapshot: string;
  provider_snapshot: string;
  status: "queued" | "running" | "succeeded" | "failed" | "no_data";
  depth: string;
  started_at: string | null;
  finished_at: string | null;
  payload_sha256: string | null;
  error_code: string | null;
}

export interface SoilObservation {
  id: string;
  variable_code_snapshot: string;
  numeric_value: number | null;
  unit: string | null;
  native_unit: string | null;
  value_status: string;
  missing_reason: string | null;
  evidence_type: string;
  temporal_kind: string;
  spatial_support: string;
  spatial_resolution_m: number | null;
  quality_status: string;
  quality_flags: string[];
  uncertainty_note: string | null;
  depth: string | null;
  depth_top_cm: number | null;
  depth_bottom_cm: number | null;
  primary_statistic: string | null;
  median: number | null;
  mean: number | null;
  lower_quantile: number | null;
  upper_quantile: number | null;
  interval_valid: boolean | null;
  texture_total: number | null;
  texture_composition_valid: boolean | null;
}

function endpoint(target: SoilTarget): string {
  return (
    `/farms/${encodeURIComponent(target.farmId)}` +
    `/fields/${encodeURIComponent(target.fieldId)}` +
    "/location/intelligence/soil/acquisitions"
  );
}

function verifyAcquisition(
  target: SoilTarget,
  acquisition: SoilAcquisition,
): SoilAcquisition {
  if (
    acquisition.field_boundary_id !== target.boundaryId ||
    acquisition.source_code_snapshot !== "soilgrids_global"
  ) {
    throw new Error("Unexpected soil acquisition scope.");
  }

  return acquisition;
}

export async function getSoilAcquisitions(
  target: SoilTarget,
  signal?: AbortSignal,
): Promise<SoilAcquisition[]> {
  const response = await apiClient.get<SoilAcquisition[]>(
    endpoint(target),
    {
      params: {
        boundary_version: target.boundaryVersion,
        limit: 100,
      },
      signal,
    },
  );

  return response.data.map(
    (item) => verifyAcquisition(target, item),
  );
}

export async function acquireSoil(
  target: SoilTarget,
  depth: SoilDepth,
  confirmed: true,
  signal?: AbortSignal,
): Promise<SoilAcquisition> {
  const response = await apiClient.post<SoilAcquisition>(
    endpoint(target),
    {
      depth,
      provider_coordinate_sharing_confirmed: confirmed,
    },
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      timeout: 1200000,
      signal,
    },
  );

  return verifyAcquisition(target, response.data);
}

export async function getSoilObservations(
  target: SoilTarget,
  acquisitionId: string,
  signal?: AbortSignal,
): Promise<SoilObservation[]> {
  const response = await apiClient.get<SoilObservation[]>(
    `${endpoint(target)}/${encodeURIComponent(acquisitionId)}/observations`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}
