import { describe, expect, it } from "vitest";

import { decisionServices } from "../../api/decision";

import type {
  DecisionEvidencePage,
  DecisionReport,
  DecisionResult,
  ReadinessStatus,
} from "../../api/decision";

import type { ProfileTarget } from "../../api/profile";

import {
  matchesDecisionEvidence,
  matchesDecisionReport,
  matchesDecisionResults,
  matchesDecisionRun,
  readinessLabels,
  readinessSummary,
  validCount,
} from "./decisionDisplay";

const target: ProfileTarget = {
  farmId: "farm",
  fieldId: "field",
  boundaryId: "boundary",
  boundaryVersion: 1,
};

const profile = {
  id: "profile",
  version: 3,
  as_of: "2026-12-19T02:55:25+05:30",
};

const statuses: ReadinessStatus[] = [
  "limited",
  "limited",
  "limited",
  "ready",
  "insufficient_data",
];

function makeReport(): DecisionReport {
  return {
    id: "run",
    profile_id: profile.id,
    profile_version: profile.version,
    boundary_id: target.boundaryId,
    profile_cutoff: profile.as_of,
    status: "succeeded",
    policy_version: "decision_readiness_v1",
    started_at: "2026-12-20T12:00:00Z",
    finished_at: "2026-12-20T12:00:01Z",
    stored_report_sha256: "a".repeat(64),
    report_integrity_verified: true,
    decision_readiness_assessed: true,
    prediction_performed: false,
    crop_recommendations_generated: false,
    external_acquisition_performed: false,

    assessments: decisionServices.map((service, index) => ({
      service_code: service,
      status: statuses[index],
      analysis_scope: "Historical readiness assessment.",
      limitations: ["Not a crop recommendation."],

      checks: [{
        code: "stored_evidence",
        status: "available",
        explanation: "Evidence is available.",
        observation_count: 1,
        context_reference_count: 0,
        context_reference_ids: [],
      }],
    })),
  };
}

function makeResults(
  report = makeReport(),
): DecisionResult[] {
  return report.assessments.map((assessment, index) => ({
    id: `result-${index}`,
    analysis_run_id: report.id,
    profile_id: report.profile_id,
    service_code: assessment.service_code,
    readiness_status: assessment.status,
    storage_status: assessment.status === "ready"
      ? "available"
      : "insufficient_data",
    title: "Decision readiness",
    summary: "Evidence assessment",
    confidence_level: "unknown",
    score: null,
    rank: null,
    evidence_count: 1,
    assessment,
  }));
}

function makeEvidence(): DecisionEvidencePage {
  return {
    result_id: "result-0",
    profile_id: "profile",
    total: 1,
    limit: 25,
    offset: 0,
    items: [{
      id: "evidence-1",
      observation_id: "observation-1",
      source_code: "fao_gaez_v5",
      variable_code: "suitability_index",
      evidence_role: "supporting",
      disposition: "usable",
      quality_status: "warning",
      evidence_type: "regional_model",
      explanation: "Selected historical evidence.",
    }],
  };
}

describe("GeoDecision readiness display", () => {

  it("preserves the three readiness labels", () => {
    expect(readinessLabels.ready).toBe("Ready");
    expect(readinessLabels.limited).toBe("Limited");
    expect(readinessLabels.insufficient_data)
      .toBe("Insufficient data");
  });

  it("preserves zero evidence", () => {
    expect(validCount(0)).toBe(true);
  });

  it.each([-1, 1.5, NaN, Infinity])(
    "rejects invalid evidence count %s",
    value => expect(validCount(value)).toBe(false),
  );

  it("accepts the complete saved profile identity", () => {
    expect(
      matchesDecisionRun(makeReport(), target, profile),
    ).toBe(true);
  });

  it("rejects a different profile", () => {
    const report = makeReport();
    report.profile_id = "other-profile";

    expect(
      matchesDecisionRun(report, target, profile),
    ).toBe(false);
  });

  it("rejects a different profile version", () => {
    const report = makeReport();
    report.profile_version = 2;

    expect(
      matchesDecisionRun(report, target, profile),
    ).toBe(false);
  });

  it("rejects a different field boundary", () => {
    const report = makeReport();
    report.boundary_id = "other-boundary";

    expect(
      matchesDecisionRun(report, target, profile),
    ).toBe(false);
  });

  it("rejects a different cutoff", () => {
    const report = makeReport();
    report.profile_cutoff = "2025-01-01T00:00:00Z";

    expect(
      matchesDecisionRun(report, target, profile),
    ).toBe(false);
  });

  it("accepts equivalent timezone representations", () => {
    const report = makeReport();

    report.profile_cutoff = new Date(
      profile.as_of,
    ).toISOString();

    expect(
      matchesDecisionRun(report, target, profile),
    ).toBe(true);
  });

  it("calculates readiness totals correctly", () => {
    expect(
      readinessSummary(makeReport().assessments),
    ).toEqual({
      ready: 1,
      limited: 3,
      insufficient_data: 1,
    });
  });

  it("rejects incomplete service collections", () => {
    expect(
      readinessSummary(
        makeReport().assessments.slice(0, 4),
      ),
    ).toBeNull();
  });

  it("rejects duplicate analytical services", () => {
    const report = makeReport();

    report.assessments[4] = report.assessments[0];

    expect(
      readinessSummary(report.assessments),
    ).toBeNull();
  });

  it("accepts a valid readiness report", () => {
    expect(
      matchesDecisionReport(
        makeReport(), target, profile, "run",
      ),
    ).toBe(true);
  });

  it("rejects an unexpected analysis ID", () => {
    expect(
      matchesDecisionReport(
        makeReport(), target, profile, "another-run",
      ),
    ).toBe(false);
  });

  it("rejects unverified report integrity", () => {
    const report = makeReport();
    report.report_integrity_verified = false;

    expect(
      matchesDecisionReport(report, target, profile, "run"),
    ).toBe(false);
  });

  it("rejects a malformed report checksum", () => {
    const report = makeReport();
    report.stored_report_sha256 = "invalid";

    expect(
      matchesDecisionReport(report, target, profile, "run"),
    ).toBe(false);
  });

  it.each([
    "prediction_performed",
    "crop_recommendations_generated",
    "external_acquisition_performed",
  ] as const)(
    "rejects unsupported claim %s",
    flag => {
      const report = makeReport();
      report[flag] = true;

      expect(
        matchesDecisionReport(report, target, profile, "run"),
      ).toBe(false);
    },
  );

  it("rejects invalid requirement counts", () => {
    const report = makeReport();

    report.assessments[0].checks[0].observation_count = -1;

    expect(
      matchesDecisionReport(report, target, profile, "run"),
    ).toBe(false);
  });

  it("rejects inconsistent context reference totals", () => {
    const report = makeReport();

    report.assessments[0].checks[0].context_reference_count = 2;

    expect(
      matchesDecisionReport(report, target, profile, "run"),
    ).toBe(false);
  });

  it("accepts five consistent decision results", () => {
    const report = makeReport();

    expect(
      matchesDecisionResults(makeResults(report), report),
    ).toBe(true);
  });

  it("rejects duplicate result identifiers", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[1].id = results[0].id;

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("rejects results from another analysis", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[0].analysis_run_id = "other-run";

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("rejects mismatched readiness status", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[0].readiness_status = "ready";

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("rejects unsupported scores", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[0].score = 0.95;

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("rejects unsupported rankings", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[0].rank = 1;

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("rejects unsupported confidence", () => {
    const report = makeReport();
    const results = makeResults(report);

    results[0].confidence_level = "high";

    expect(
      matchesDecisionResults(results, report),
    ).toBe(false);
  });

  it("accepts a valid evidence page", () => {
    expect(
      matchesDecisionEvidence(
        makeEvidence(), makeResults()[0], 0,
      ),
    ).toBe(true);
  });

  it("preserves an empty evidence page", () => {
    const page = makeEvidence();
    const result = makeResults()[0];

    page.total = 0;
    page.items = [];
    result.evidence_count = 0;

    expect(
      matchesDecisionEvidence(page, result, 0),
    ).toBe(true);
  });

  it("rejects cross-profile evidence", () => {
    const page = makeEvidence();
    page.profile_id = "other-profile";

    expect(
      matchesDecisionEvidence(page, makeResults()[0], 0),
    ).toBe(false);
  });

  it("rejects cross-result evidence", () => {
    const page = makeEvidence();
    page.result_id = "other-result";

    expect(
      matchesDecisionEvidence(page, makeResults()[0], 0),
    ).toBe(false);
  });

  it("rejects incorrect evidence totals", () => {
    const page = makeEvidence();
    page.total = 2;

    expect(
      matchesDecisionEvidence(page, makeResults()[0], 0),
    ).toBe(false);
  });

  it("rejects reference-only observations", () => {
    const page = makeEvidence();
    page.items[0].disposition = "reference_only";

    expect(
      matchesDecisionEvidence(page, makeResults()[0], 0),
    ).toBe(false);
  });

  it("rejects duplicate observation evidence", () => {
    const page = makeEvidence();
    const result = makeResults()[0];

    page.items.push({
      ...page.items[0],
      id: "different-link",
    });

    page.total = 2;
    result.evidence_count = 2;

    expect(
      matchesDecisionEvidence(page, result, 0),
    ).toBe(false);
  });

  it("rejects incomplete evidence pagination", () => {
    const page = makeEvidence();
    const result = makeResults()[0];

    page.total = 26;
    result.evidence_count = 26;

    expect(
      matchesDecisionEvidence(page, result, 0),
    ).toBe(false);
  });

});
