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


export interface AdministrativeRegion {
  country_code?: string | null;
  country?: string | null;
  state?: string | null;
  district?: string | null;
  source?: string | null;
}


export interface AdministrativeContext {
  status: AdministrativeStatus;
  region: AdministrativeRegion | null;
  candidate_count: number;
  method: string;
  source?: string | null;
}


export interface LocationResponse {
  farm_id: string;
  field_id: string;
  boundary_id: string;
  boundary_version: number;
  srid: number;
  area_m2: number | string;
  centroid: SpatialPoint;
  representative_point: SpatialPoint;
  bounding_box: SpatialBoundingBox;
  administrative_context: AdministrativeContext;
}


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