import { apiClient } from "./client";

export interface HydrologyTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export type HydrologyStatus =
  | "complete"
  | "partial"
  | "no_data"
  | "inconsistent"
  | "not_configured";

export interface GeometryRepair {
  repair_version: string | null;
  repair_method: string | null;
  comparison_method: string | null;
  repair_report_sha256: string;
  original_geometry_sha256: string | null;
  repaired_geometry_sha256: string | null;
  original_validity_reason: string | null;
  area_change_percent: number | null;
  method_difference_percent: number | null;
  maximum_bound_change_degrees: number | null;
  screening_status: "verified_repair";
  original_archive_preserved: boolean | null;
  ground_truth_validated: boolean | null;
}

export interface HydrologicalBasin {
  dataset_id: string;
  level: 6 | 8;
  basin_id: string;
  pfaf_id: string;
  next_downstream_id: string | null;
  main_basin_id: string | null;
  sub_basin_area_km2: number | null;
  upstream_area_km2: number | null;
  endorheic_indicator: number | null;
  coastal_indicator: number | null;
  intersection_area_m2: number;
  field_coverage_percent: number;
  geometry_repaired: boolean;
  geometry_repair: GeometryRepair | null;
}

export interface HydrologicalLevel {
  level: 6 | 8;
  status: HydrologyStatus;
  basin_count: number;
  combined_coverage_percent: number | null;
  combined_intersection_area_m2: number | null;
  overlapping_basin_area_m2: number | null;
  uncovered_field_area_m2: number | null;
  dominant_basin_id: string | null;
  basins: HydrologicalBasin[];
}

export interface HydrologicalHierarchy {
  child_level: 8;
  child_basin_id: string;
  child_pfaf_id: string;
  parent_level: 6;
  parent_basin_id: string | null;
  expected_parent_pfaf_id: string;
  status:
    | "verified"
    | "unverified"
    | "ambiguous"
    | "inconsistent";
}

export interface HydrologicalDataset {
  dataset_id: string;
  dataset_name: string;
  dataset_version: string;
  region: string;
  basin_level: 6 | 8;
  archive_filename: string;
  download_url: string;
  archive_sha256: string;
  expected_feature_count: number;
  actual_feature_count: number;
  license_name: string;
  license_url: string;
  license_status: "permitted";
  license_checked_at: string;
  attribution: string;
  validation_status: "validated";
  repaired_feature_count: number | null;
  repair_report_sha256: string | null;
}

export interface HydrologyResponse {
  field_id: string;
  field_boundary_id: string;
  boundary_version: number;
  status: HydrologyStatus;
  source_code: string;
  region: string;
  processing_version: string;
  repository_version: string;
  source_crs: string;
  area_crs: string;
  field_area_m2: number;
  field_area_hectares: number;
  area_tolerance_m2: number;
  spatial_support: string | null;
  levels: HydrologicalLevel[];
  hierarchy: HydrologicalHierarchy[];
  dataset_provenance: HydrologicalDataset[];
  quality_flags: string[];
  interpretation_limitations: string[];
}

export async function getHydrology(
  target: HydrologyTarget,
  signal?: AbortSignal,
): Promise<HydrologyResponse> {
  const path =
    `/farms/${encodeURIComponent(target.farmId)}` +
    `/fields/${encodeURIComponent(target.fieldId)}` +
    "/location/intelligence/hydrology";

  const response = await apiClient.get<HydrologyResponse>(
    path,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}
