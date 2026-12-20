import { apiClient } from "./client";
import type { ProfileTarget } from "./profile";

export const decisionServices = [
  "crop_suitability",
  "water",
  "crop_health",
  "climate",
  "risk",
] as const;

export type DecisionService = typeof decisionServices[number];

export type ReadinessStatus =
  | "ready"
  | "limited"
  | "insufficient_data";

export interface DecisionRun {
  id: string;
  profile_id: string;
  profile_version: number;
  boundary_id: string;
  profile_cutoff: string;
  status: string;
  policy_version: string;
  started_at: string;
  finished_at: string;
}

export interface DecisionHistory {
  total: number;
  limit: number;
  offset: number;
  items: DecisionRun[];
}

export interface ReadinessCheck {
  code: string;
  status: "available" | "missing" | "not_evaluated";
  explanation: string;
  observation_count: number;
  context_reference_count: number;
  context_reference_ids: string[];
}

export interface DecisionAssessment {
  service_code: DecisionService;
  status: ReadinessStatus;
  analysis_scope: string;
  checks: ReadinessCheck[];
  limitations: string[];
}

export interface DecisionReport extends DecisionRun {
  stored_report_sha256: string;
  report_integrity_verified: boolean;
  decision_readiness_assessed: boolean;
  prediction_performed: boolean;
  crop_recommendations_generated: boolean;
  external_acquisition_performed: boolean;
  assessments: DecisionAssessment[];
}

export interface DecisionResult {
  id: string;
  analysis_run_id: string;
  profile_id: string;
  service_code: DecisionService;
  readiness_status: ReadinessStatus;
  storage_status: string;
  title: string;
  summary: string;
  confidence_level: string;
  score: number | null;
  rank: number | null;
  evidence_count: number;
  assessment: DecisionAssessment;
}

export interface DecisionEvidence {
  id: string;
  observation_id: string;
  source_code: string;
  variable_code: string;
  evidence_role: "supporting" | "limiting";
  disposition: string;
  quality_status: string;
  evidence_type: string;
  explanation: string | null;
}

export interface DecisionEvidencePage {
  result_id: string;
  profile_id: string;
  total: number;
  limit: number;
  offset: number;
  items: DecisionEvidence[];
}

export interface DecisionGeneration extends DecisionRun {
  decision_result_count: number;
  decision_evidence_count: number;
  stored_report_sha256: string;
  decision_readiness_assessed: boolean;
  previous_runs_preserved: boolean;
  prediction_performed: boolean;
  crop_recommendations_generated: boolean;
  external_acquisition_performed: boolean;
}

export const decisionPath = (target: ProfileTarget) =>
  `/farms/${encodeURIComponent(target.farmId)}/fields/${encodeURIComponent(target.fieldId)}/location/intelligence/decisions/readiness/runs`;

export async function getDecisionHistory(
  target: ProfileTarget,
  profileId: string,
  offset = 0,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<DecisionHistory>(
    decisionPath(target),
    {
      params: {
        boundary_version: target.boundaryVersion,
        profile_id: profileId,
        limit: 20,
        offset,
      },
      signal,
    },
  );

  return response.data;
}

export async function getDecisionReport(
  target: ProfileTarget,
  runId: string,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<DecisionReport>(
    `${decisionPath(target)}/${encodeURIComponent(runId)}`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}

export async function getDecisionResults(
  target: ProfileTarget,
  runId: string,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<DecisionResult[]>(
    `${decisionPath(target)}/${encodeURIComponent(runId)}/results`,
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      signal,
    },
  );

  return response.data;
}

export async function getDecisionEvidence(
  target: ProfileTarget,
  runId: string,
  resultId: string,
  offset = 0,
  signal?: AbortSignal,
) {
  const response = await apiClient.get<DecisionEvidencePage>(
    `${decisionPath(target)}/${encodeURIComponent(runId)}/results/${encodeURIComponent(resultId)}/evidence`,
    {
      params: {
        boundary_version: target.boundaryVersion,
        limit: 25,
        offset,
      },
      signal,
    },
  );

  return response.data;
}

export async function generateDecision(
  target: ProfileTarget,
  profileId: string,
) {
  const response = await apiClient.post<DecisionGeneration>(
    decisionPath(target),
    {
      profile_id: profileId,
      generation_confirmed: true,
    },
    {
      params: {
        boundary_version: target.boundaryVersion,
      },
      timeout: 120000,
    },
  );

  return response.data;
}
