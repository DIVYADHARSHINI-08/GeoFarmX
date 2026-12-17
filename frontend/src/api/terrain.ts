import { apiClient } from "./client";

export interface TerrainTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export interface TerrainAcquisition {
  id: string;
  field_boundary_id: string;
  source_code_snapshot: string;
  provider_snapshot: string;
  dataset_version_snapshot: string | null;
  license_identifier_snapshot: string | null;
  attribution_snapshot: string | null;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  payload_sha256: string | null;
  error_code: string | null;
}

export interface TerrainObservation {
  id: string;
  variable_code_snapshot: string;
  numeric_value: number | null;
  unit: string;
  value_status: string;
  missing_reason: string | null;
  evidence_type: string;
  temporal_kind: string;
  spatial_support: string;
  spatial_resolution_m: number | null;
  valid_pixel_fraction: number | null;
  quality_status: string;
  quality_flags: string[];
  uncertainty_note: string | null;
  processing_version: string | null;
  summary: Record<string, number | null>;
  selected_pixel_count: number | null;
  vertical_reference: string | null;
  pixel_selection: string | null;
}

function acquisitionPath(target: TerrainTarget): string {
  return (
    `/farms/${encodeURIComponent(target.farmId)}` +
    `/fields/${encodeURIComponent(target.fieldId)}` +
    "/location/intelligence/terrain/acquisitions"
  );
}

export async function listTerrainAcquisitions(
  target: TerrainTarget,
  signal?: AbortSignal,
): Promise<TerrainAcquisition[]> {
  const response = await apiClient.get<TerrainAcquisition[]>(
    acquisitionPath(target),
    {
      params: {
        boundary_version: target.boundaryVersion,
        limit: 100,
        offset: 0,
      },
      signal,
    },
  );

  return response.data;
}

export async function acquireTerrain(
  target: TerrainTarget,
  consent: boolean,
  signal?: AbortSignal,
): Promise<TerrainAcquisition> {
  if (!consent) {
    throw new Error("Terrain acquisition consent is required.");
  }

  const response = await apiClient.post<TerrainAcquisition>(
    acquisitionPath(target),
    {
      provider_coordinate_sharing_confirmed: true,
    },
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      timeout: 1200000,
      signal,
    },
  );

  return response.data;
}

export async function getTerrainObservations(
  target: TerrainTarget,
  acquisitionId: string,
  signal?: AbortSignal,
): Promise<TerrainObservation[]> {
  const response = await apiClient.get<TerrainObservation[]>(
    `${acquisitionPath(target)}/${encodeURIComponent(acquisitionId)}/observations`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}
