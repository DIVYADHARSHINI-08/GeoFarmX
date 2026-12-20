import { decisionServices } from "../../api/decision";

import type {
  DecisionAssessment,
  DecisionEvidencePage,
  DecisionReport,
  DecisionResult,
  DecisionRun,
  DecisionService,
  ReadinessStatus,
} from "../../api/decision";

import type {
  ProfileHeader,
  ProfileTarget,
} from "../../api/profile";

export type SelectedProfile = Pick<
  ProfileHeader,
  "id" | "version" | "as_of"
>;

export const serviceLabels: Record<DecisionService, string> = {
  crop_suitability: "Crop suitability",
  water: "Water intelligence",
  crop_health: "Crop health",
  climate: "Climate intelligence",
  risk: "Risk intelligence",
};

export const readinessLabels: Record<ReadinessStatus, string> = {
  ready: "Ready",
  limited: "Limited",
  insufficient_data: "Insufficient data",
};

export function validCount(value: number): boolean {
  return Number.isSafeInteger(value) && value >= 0;
}

export function matchesDecisionRun(
  run: DecisionRun,
  target: ProfileTarget,
  profile: SelectedProfile,
): boolean {
  const cutoff = Date.parse(run.profile_cutoff);

  return (
    typeof run.id === "string" &&
    run.id.length > 0 &&
    run.profile_id === profile.id &&
    run.profile_version === profile.version &&
    run.boundary_id === target.boundaryId &&
    Number.isFinite(cutoff) &&
    cutoff === Date.parse(profile.as_of) &&
    run.status === "succeeded" &&
    run.policy_version === "decision_readiness_v1"
  );
}

export function readinessSummary(
  assessments: DecisionAssessment[],
) {
  const counts = {
    ready: 0,
    limited: 0,
    insufficient_data: 0,
  };

  if (!Array.isArray(assessments) || assessments.length !== 5) {
    return null;
  }

  const services = new Set(
    assessments.map(item => item.service_code),
  );

  if (
    services.size !== 5 ||
    !decisionServices.every(code => services.has(code))
  ) {
    return null;
  }

  for (const item of assessments) {
    if (!Object.prototype.hasOwnProperty.call(counts, item.status)) {
      return null;
    }

    counts[item.status]++;
  }

  return counts;
}

export function matchesDecisionReport(
  report: DecisionReport,
  target: ProfileTarget,
  profile: SelectedProfile,
  runId: string,
): boolean {
  return (
    report.id === runId &&
    matchesDecisionRun(report, target, profile) &&
    report.report_integrity_verified === true &&
    report.decision_readiness_assessed === true &&
    report.prediction_performed === false &&
    report.crop_recommendations_generated === false &&
    report.external_acquisition_performed === false &&
    /^[a-f0-9]{64}$/.test(report.stored_report_sha256) &&
    readinessSummary(report.assessments) !== null &&
    report.assessments.every(item =>
      typeof item.analysis_scope === "string" &&
      Array.isArray(item.limitations) &&
      item.limitations.every(note => typeof note === "string") &&
      Array.isArray(item.checks) &&
      item.checks.every(check =>
        typeof check.code === "string" &&
        typeof check.explanation === "string" &&
        ["available", "missing", "not_evaluated"].includes(check.status) &&
        validCount(check.observation_count) &&
        validCount(check.context_reference_count) &&
        Array.isArray(check.context_reference_ids) &&
        check.context_reference_ids.length === check.context_reference_count
      )
    )
  );
}

export function matchesDecisionResults(
  results: DecisionResult[],
  report: DecisionReport,
): boolean {
  if (!Array.isArray(results) || results.length !== 5) {
    return false;
  }

  return (
    new Set(results.map(item => item.id)).size === 5 &&
    new Set(results.map(item => item.service_code)).size === 5 &&
    results.every(item => {
      const assessment = report.assessments.find(
        a => a.service_code === item.service_code,
      );

      return (
        assessment !== undefined &&
        item.analysis_run_id === report.id &&
        item.profile_id === report.profile_id &&
        item.readiness_status === assessment.status &&
        item.storage_status === (
          assessment.status === "ready"
            ? "available"
            : "insufficient_data"
        ) &&
        item.score === null &&
        item.rank === null &&
        item.confidence_level === "unknown" &&
        validCount(item.evidence_count)
      );
    })
  );
}

export function matchesDecisionEvidence(
  page: DecisionEvidencePage,
  result: DecisionResult,
  offset: number,
): boolean {
  return (
    page.result_id === result.id &&
    page.profile_id === result.profile_id &&
    page.total === result.evidence_count &&
    page.offset === offset &&
    page.limit === 25 &&
    validCount(page.total) &&
    validCount(page.offset) &&
    Array.isArray(page.items) &&
    page.items.length === Math.max(
      0,
      Math.min(page.limit, page.total - offset),
    ) &&
    new Set(page.items.map(item => item.observation_id)).size
      === page.items.length &&
    page.items.every(item =>
      item.disposition === "usable" &&
      ["supporting", "limiting"].includes(item.evidence_role) &&
      typeof item.source_code === "string" &&
      item.source_code.length > 0 &&
      typeof item.variable_code === "string" &&
      item.variable_code.length > 0
    )
  );
}
