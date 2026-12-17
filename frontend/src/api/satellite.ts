import { apiClient } from "./client";

export interface SatelliteAcquisition {
  id: string;
  field_boundary_id: string;
  source_code_snapshot: string;
  provider_snapshot: string;
  dataset_version_snapshot: string | null;
  license_identifier_snapshot: string | null;
  attribution_snapshot: string | null;
  status: string;
  start_date: string | null;
  end_date: string | null;
  started_at: string | null;
  finished_at: string | null;
  payload_sha256: string | null;
  error_code: string | null;
}

export interface NDVISummary {
  minimum: number;
  maximum: number;
  mean: number;
  median: number;
  standard_deviation: number;
  p10: number;
  p90: number;
}

export interface SatelliteObservation {
  id: string;
  variable_code_snapshot: string;
  numeric_value: number | null;
  unit: string | null;
  value_status: string;
  missing_reason: string | null;
  evidence_type: string;
  temporal_kind: string;
  spatial_support: string;
  spatial_resolution_m: number | null;
  valid_from: string | null;
  valid_to: string | null;
  valid_pixel_fraction: number | null;
  quality_status: string;
  quality_flags: string[];
  uncertainty_note: string | null;
  processing_version: string;
  scene_id: string | null;
  collection: string | null;
  acquisition_time: string | null;
  scene_cloud_cover: number | null;
  selected_pixel_count: number | null;
  valid_pixel_count: number | null;
  excluded_pixel_count: number | null;
  minimum_valid_fraction: number | null;
  minimum_valid_pixels: number | null;
  classification_resolution_m: number | null;
  scl_resampling: string | null;
  pixel_selection: string | null;
  search_truncated: boolean | null;
  adapter_version: string | null;
  analysis_status: string | null;
  publishable: boolean;
  summary: NDVISummary | null;
  ndvi_map_available: boolean;
  attribution: string | null;
}

export interface SatelliteAcquisitionRequest {
  start_date: string;
  end_date: string;
  provider_coordinate_sharing_confirmed: true;
}

function satelliteEndpoint(
  farmId: string,
  fieldId: string,
): string {
  return (
    `/farms/${encodeURIComponent(farmId)}` +
    `/fields/${encodeURIComponent(fieldId)}` +
    "/location/intelligence/satellite/acquisitions"
  );
}

export async function getSatelliteAcquisitions(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  signal?: AbortSignal,
): Promise<SatelliteAcquisition[]> {
  const response = await apiClient.get<
    SatelliteAcquisition[]
  >(
    satelliteEndpoint(farmId, fieldId),
    {
      params: {
        boundary_version: boundaryVersion,
        limit: 100,
      },
      signal,
    },
  );

  return response.data;
}

export async function acquireSatelliteData(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  request: SatelliteAcquisitionRequest,
  signal?: AbortSignal,
): Promise<SatelliteAcquisition> {
  const response = await apiClient.post<
    SatelliteAcquisition
  >(
    satelliteEndpoint(farmId, fieldId),
    request,
    {
      params: {
        boundary_version: boundaryVersion,
      },
      timeout: 600000,
      signal,
    },
  );

  return response.data;
}

export async function getSatelliteObservations(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  acquisitionId: string,
  signal?: AbortSignal,
): Promise<SatelliteObservation[]> {
  const response = await apiClient.get<
    SatelliteObservation[]
  >(
    `${satelliteEndpoint(farmId, fieldId)}` +
      `/${encodeURIComponent(acquisitionId)}/observations`,
    {
      params: {
        boundary_version: boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}


export interface NDVIMapBounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

export interface NDVIMapLegendEntry {
  minimum: number;
  maximum: number;
  color: string;
}

export interface SatelliteNDVIMapResponse {
  acquisition_id: string;
  field_boundary_id: string;
  scene_id: string;
  collection: string;
  acquisition_time: string | null;
  visualization_version: string;
  image_format: string;
  image_base64: string;
  image_sha256: string;
  width: number;
  height: number;
  display_crs: string;
  source_crs: string;
  native_resolution_m: number | null;
  resampling: string;
  bounds: NDVIMapBounds;
  legend: NDVIMapLegendEntry[];
  nodata_transparent: boolean;
  visualization_only: boolean;
  source_manifest_sha256: string;
  attribution: string;
}

export async function getSatelliteNDVIMap(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  acquisitionId: string,
  signal?: AbortSignal,
): Promise<SatelliteNDVIMapResponse> {
  const response = await apiClient.get<
    SatelliteNDVIMapResponse
  >(
    `${satelliteEndpoint(farmId, fieldId)}` +
      `/${encodeURIComponent(acquisitionId)}/ndvi-map`,
    {
      params: {
        boundary_version: boundaryVersion,
      },
      timeout: 120000,
      signal,
    },
  );

  return response.data;
}


export interface NDVITimeSeriesPoint {
  acquisition_id: string;
  observation_id: string;
  scene_id: string;
  collection: string;
  acquisition_time: string;
  mean_ndvi: number | null;
  median_ndvi: number | null;
  minimum_ndvi: number | null;
  maximum_ndvi: number | null;
  p10: number | null;
  p90: number | null;
  valid_pixel_fraction: number | null;
  selected_pixel_count: number | null;
  valid_pixel_count: number | null;
  quality_status: string;
  quality_flags: string[];
  value_status: string;
  missing_reason: string | null;
  processing_version: string;
  search_truncated: boolean;
  publishable: boolean;
}

export interface NDVITimeSeriesResponse {
  field_boundary_id: string;
  source_code: string;
  point_count: number;
  usable_point_count: number;
  missing_point_count: number;
  duplicate_scene_count: number;
  excluded_invalid_record_count: number;
  history_truncated: boolean;
  processing_versions: string[];
  points: NDVITimeSeriesPoint[];
}

export async function getSatelliteTimeSeries(
  farmId: string,
  fieldId: string,
  boundaryVersion: number,
  signal?: AbortSignal,
): Promise<NDVITimeSeriesResponse> {
  const endpoint = satelliteEndpoint(
    farmId,
    fieldId,
  ).replace(
    /\/acquisitions$/,
    "/ndvi-timeseries",
  );

  const response = await apiClient.get<
    NDVITimeSeriesResponse
  >(
    endpoint,
    {
      params: {
        boundary_version: boundaryVersion,
        limit: 200,
      },
      signal,
    },
  );

  return response.data;
}
