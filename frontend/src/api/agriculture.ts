import { apiClient } from "./client";

export const supportedCrops = ["CSV", "SOY", "ALF"] as const;

export type CropCode = typeof supportedCrops[number];

export interface AgricultureTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export interface AgricultureAcquisition {
  id: string;
  field_boundary_id: string;
  source_code: string;
  provider: string;
  dataset_version: string;
  license_identifier: string | null;
  attribution: string | null;
  status: string;
  crop_code: string;
  reference_period: string;
  management: string;
  climate_model: string;
  started_at: string;
  finished_at: string | null;
  payload_sha256: string | null;
  error_code: string | null;
}

export interface AgricultureClass {
  class_code: number;
  class_label: string;
  intersection_area_m2: number;
  field_coverage_percent: number;
}

export interface AgricultureObservation {
  id: string;
  acquisition_id: string;
  field_boundary_id: string;
  crop_code: string;
  reference_period: string;
  management: string;
  climate_model: string;
  suitability_index: number | null;
  unit: string | null;
  value_status: string;
  missing_reason: string | null;
  evidence_type: string;
  quality_status: string;
  quality_flags: string[];
  native_cell_count: number;
  valid_cell_count: number;
  valid_area_fraction: number;
  minimum_valid_fraction: number;
  publishable: boolean;
  field_area_m2: number;
  class_distribution: AgricultureClass[];
  decision_readiness_assessed: boolean;
  limitations: string[];
  attribution: string | null;
}

export interface AgricultureProvenance {
  acquisition_id: string;
  field_boundary_id: string;
  source_code: string;
  provider: string;
  dataset_version: string;
  crop_code: string;
  reference_period: string;
  management: string;
  climate_model: string;
  resolution_degrees: number;
  native_crs: string;
  area_crs: string;
  license_identifier: string | null;
  attribution: string | null;
  adapter_version: string;
  payload_sha256: string;
  source_generation_pinned: boolean;
  full_source_checksum_verified: boolean;
  assets: Array<{
    indicator: string;
    object_name: string;
    generation: string;
    size_bytes: number;
    provider_crc32c: string | null;
  }>;
  limitations: string[];
}

export const agriculturePageSize = 20;

const requestKeys = {"crop": "crop_code", "period": "period_code", "management": "management_code", "consent": "provider_coordinate_sharing_confirmed"};

export function agriculturePath(t: AgricultureTarget) {
  return `/farms/${encodeURIComponent(t.farmId)}/fields/${encodeURIComponent(t.fieldId)}/location/intelligence/agriculture/acquisitions`;
}

export function acquisitionPayload(
  crop: CropCode,
  confirmed: boolean,
) {
  if (!supportedCrops.includes(crop) || confirmed !== true) {
    throw new Error("An eligible crop and explicit consent are required.");
  }

  return {
    [requestKeys.crop]: crop,
    [requestKeys.period]: "HP0120",
    [requestKeys.management]: "LRLM",
    [requestKeys.consent]: true,
  };
}

export async function getAgricultureHistory(
  t: AgricultureTarget,
  offset = 0,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<AgricultureAcquisition[]>(
    agriculturePath(t),
    {
      params: {
        boundary_version: t.boundaryVersion,
        limit: agriculturePageSize,
        offset,
      },
      signal,
    },
  );

  return response.data;
}

export async function getAgricultureObservations(
  t: AgricultureTarget,
  id: string,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<AgricultureObservation[]>(
    `${agriculturePath(t)}/${encodeURIComponent(id)}/observations`,
    {
      params: { boundary_version: t.boundaryVersion },
      signal,
    },
  );

  return response.data;
}

export async function getAgricultureProvenance(
  t: AgricultureTarget,
  id: string,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<AgricultureProvenance>(
    `${agriculturePath(t)}/${encodeURIComponent(id)}/provenance`,
    {
      params: { boundary_version: t.boundaryVersion },
      signal,
    },
  );

  return response.data;
}

export async function acquireAgriculture(
  t: AgricultureTarget,
  crop: CropCode,
  confirmed: boolean,
) {
  const response = await apiClient.post<AgricultureAcquisition>(
    agriculturePath(t),
    acquisitionPayload(crop, confirmed),
    {
      params: { boundary_version: t.boundaryVersion },
      timeout: 180000,
    },
  );

  return response.data;
}
