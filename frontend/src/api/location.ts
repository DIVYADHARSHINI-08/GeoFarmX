
import { apiClient } from "./client";


export interface SpatialPoint {
  latitude: number;
  longitude: number;
}


export interface SpatialBoundingBox {
  west: number;
  south: number;
  east: number;
  north: number;
}


export type AdministrativeStatus =
  | "resolved"
  | "unresolved"
  | "ambiguous"
  | "not_configured";


export type AdministrativeLevel =
  | 0
  | 1
  | 2;


export interface AdministrativeRegion {
  country_code: string;
  country: string;
  state: string | null;
  district: string | null;
}


export interface AdministrativeSource {
  provider: string;
  dataset_name: string;
  version: string;
  license: string;
  source_url: string | null;
  is_synthetic: boolean;
}


export interface AdministrativeLevelSource {
  admin_level: AdministrativeLevel;

  dataset_id: string;

  source_id: string;

  boundary_id: string;

  feature_code: string;

  provider: string;

  dataset_name: string;

  version: string;

  license: string;

  source_url: string | null;

  sha256: string;

  is_synthetic: boolean;
}


export interface AdministrativeContext {
  status: AdministrativeStatus;

  region: AdministrativeRegion | null;

  source: AdministrativeSource | null;

  candidate_count: number;

  method: "whole_field_coverage";

  resolved_level: AdministrativeLevel | null;

  reason: string | null;

  level_sources: AdministrativeLevelSource[];
}


export interface LocationResponse {
  farm_id: string;

  field_id: string;

  boundary_id: string;

  boundary_version: number;

  srid: 4326;

  area_m2: number | string;

  centroid: SpatialPoint;

  representative_point: SpatialPoint;

  bounding_box: SpatialBoundingBox;

  administrative_context: AdministrativeContext;
}


/**
 * Retrieve spatial and administrative intelligence
 * for a specific registered field boundary version.
 */
export async function getFieldLocation(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  signal?: AbortSignal,
): Promise<LocationResponse> {

  const response =
    await apiClient.get<LocationResponse>(
      `/farms/${encodeURIComponent(farmId)}/fields/${encodeURIComponent(fieldId)}/location`,
      {
        params: {
          boundary_version: boundaryVersion,
        },
        signal,
      },
    );

  return response.data;
}
