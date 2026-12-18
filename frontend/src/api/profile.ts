import { apiClient } from "./client";

export const profileSections = [
  "location", "agricultural", "soil", "terrain",
  "weather", "climate", "vegetation", "hydrology",
] as const;
export type SectionName = typeof profileSections[number];
export type Disposition = "usable" | "reference_only" | "missing" | "excluded";
export type SectionStatus = "available" | "partial" | "no_data" | "stale" | "not_configured" | "not_evaluated";

export interface ProfileTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}
export interface ProfileHeader {
  id: string;
  field_boundary_id: string;
  version: number;
  schema_version: string;
  generation_version: string;
  status: "draft" | "partial" | "ready";
  as_of: string;
  created_at: string;
}
export interface ProfileHistory {
  field_boundary_id: string;
  items: ProfileHeader[];
  limit: number;
  offset: number;
  has_more: boolean;
}
export interface SectionSnapshot {
  status: SectionStatus;
  data: Record<string, unknown>;
  source_codes: string[];
  evidence_counts: Record<Disposition | "linked", number>;
  context_references: Array<{
    reference_id: string;
    reference_type: string;
    source_code: string | null;
    dataset_version: string | null;
    checksum_sha256: string | null;
    attribution: string | null;
    license_identifier: string | null;
  }>;
  limitations: string[];
}
export interface ProfileDetail extends ProfileHeader {
  identity: {
    farm_id: string;
    field_id: string;
    field_boundary_id: string;
    boundary_version: number;
    area_m2: number;
    srid: number;
    geometry_sha256: string;
  };
  sections: Record<SectionName, SectionSnapshot>;
  quality_summary: {
    section_count: number;
    available_section_count: number;
    linked_observation_count: number;
    usable_observation_count: number;
    reference_only_observation_count: number;
    missing_observation_count: number;
    excluded_observation_count: number;
    decision_readiness_assessed: boolean;
    interpretation: string;
  };
  snapshot_only: true;
  interpretation_limitations: string[];
}
export interface ProfileEvidence {
  section: SectionName;
  observation_id: string;
  acquisition_id: string;
  field_boundary_id: string;
  source_code: string;
  variable_code: string;
  disposition: Disposition;
  evidence_role: "primary" | "historical" | "supporting";
  quality_status: string;
  evidence_type: string;
  temporal_kind: string;
  spatial_support: string;
  unit: string | null;
  available_at: string;
  valid_from: string | null;
  valid_to: string | null;
  issued_at: string | null;
  reason: string | null;
}
export interface ProfileEvidencePage {
  profile_id: string;
  field_boundary_id: string;
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  items: ProfileEvidence[];
}

export const profilePath = (t: ProfileTarget) =>
  `/farms/${encodeURIComponent(t.farmId)}/fields/${encodeURIComponent(t.fieldId)}/location/intelligence/profiles`;

export async function getProfileHistory(t: ProfileTarget, offset = 0, signal?: AbortSignal) {
  const response = await apiClient.get<ProfileHistory>(profilePath(t), {
    params: { boundary_version: t.boundaryVersion, limit: 20, offset },
    signal,
  });
  return response.data;
}

export async function getProfile(t: ProfileTarget, id: string, signal?: AbortSignal) {
  const response = await apiClient.get<ProfileDetail>(
    `${profilePath(t)}/${encodeURIComponent(id)}`,
    { params: { boundary_version: t.boundaryVersion }, signal },
  );
  return response.data;
}

export async function getProfileEvidence(t: ProfileTarget, id: string,
  options: { section?: SectionName; disposition?: Disposition; offset: number },
  signal?: AbortSignal,
) {
  const response = await apiClient.get<ProfileEvidencePage>(
    `${profilePath(t)}/${encodeURIComponent(id)}/evidence`,
    { params: { boundary_version: t.boundaryVersion, limit: 25, ...options }, signal },
  );
  return response.data;
}

export async function generateProfile(t: ProfileTarget) {
  const response = await apiClient.post<ProfileHeader & {
    linked_observation_count: number;
    decision_readiness_assessed: false;
    external_acquisition_performed: false;
    previous_versions_preserved: true;
  }>(profilePath(t), { confirm_profile_generation: true }, {
    params: { boundary_version: t.boundaryVersion },
    timeout: 120000,
  });
  return response.data;
}
