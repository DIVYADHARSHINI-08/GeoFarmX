import { describe, expect, it } from "vitest";

import {
  parseGaezProfile,
  profileCoverage,
  profileSuitability,
} from "./profileAgricultureDisplay";

const scenario = {
  source_code: "fao_gaez_v5",
  dataset_version: "5",
  crop_code: "CSV",
  reference_period: "2001-2020",
  management: "rainfed_low_input",
  climate_model: "AgERA5",
  scenario: "historical",
  observation_id: "observation-1",
  acquisition_id: "acquisition-1",
  payload_sha256: "a".repeat(64),
  suitability_index: 72.58,
  valid_area_fraction: 1,
  native_cell_count: 4,
  valid_cell_count: 4,
  eligible_acquisition_count: 2,
  quality_status: "warning",
  source_generation_pinned: true,
  decision_readiness_assessed: false,
};

const snapshot = {
  fusion_version: "gaez_profile_fusion_v1",
  linked_observation_count: 2,
  selected_scenario_count: 1,
  superseded_acquisition_count: 1,
  decision_readiness_assessed: false,
  evidence_counts: {
    usable: 1,
    reference_only: 1,
    missing: 0,
    excluded: 0,
  },
  scenarios: [scenario],
};

describe("Unified profile agricultural display", () => {
  it("preserves older profile snapshots", () => {
    expect(parseGaezProfile({}).kind).toBe("legacy");
  });

  it("accepts a valid consolidated agricultural snapshot", () => {
    const result = parseGaezProfile({
      gaez_suitability: snapshot,
    });

    expect(result.kind).toBe("valid");

    if (result.kind === "valid") {
      expect(result.linked).toBe(2);
      expect(result.selected).toBe(1);
      expect(result.superseded).toBe(1);
    }
  });

  it("preserves legitimate zero suitability", () => {
    expect(profileSuitability(0)).toBe(0);
  });

  it("rejects a missing suitability value", () => {
    expect(profileSuitability(null)).toBeNull();
  });

  it("rejects an out-of-range suitability value", () => {
    expect(profileSuitability(101)).toBeNull();
  });

  it("rejects nonfinite suitability", () => {
    expect(profileSuitability(Infinity)).toBeNull();
  });

  it("converts fractional coverage correctly", () => {
    expect(profileCoverage(1)).toBe(100);
  });

  it("rejects invalid coverage", () => {
    expect(profileCoverage(1.1)).toBeNull();
  });

  it("rejects inconsistent evidence totals", () => {
    expect(parseGaezProfile({
      gaez_suitability: {
        ...snapshot,
        linked_observation_count: 3,
      },
    }).kind).toBe("invalid");
  });

  it("withholds scenarios with insufficient coverage", () => {
    expect(parseGaezProfile({
      gaez_suitability: {
        ...snapshot,
        scenarios: [{
          ...scenario,
          valid_area_fraction: 0.5,
        }],
      },
    }).kind).toBe("invalid");
  });

  it("rejects unexpected decision readiness assertions", () => {
    expect(parseGaezProfile({
      gaez_suitability: {
        ...snapshot,
        decision_readiness_assessed: true,
      },
    }).kind).toBe("invalid");
  });

  it("rejects duplicated selected crop scenarios", () => {
    expect(parseGaezProfile({
      gaez_suitability: {
        ...snapshot,
        linked_observation_count: 2,
        selected_scenario_count: 2,
        superseded_acquisition_count: 0,
        evidence_counts: {
          usable: 2,
          reference_only: 0,
          missing: 0,
          excluded: 0,
        },
        scenarios: [
          scenario,
          {
            ...scenario,
            observation_id: "observation-2",
          },
        ],
      },
    }).kind).toBe("invalid");
  });

  it("preserves an empty agricultural snapshot", () => {
    expect(parseGaezProfile({
      gaez_suitability: {
        ...snapshot,
        linked_observation_count: 0,
        selected_scenario_count: 0,
        superseded_acquisition_count: 0,
        evidence_counts: {
          usable: 0,
          reference_only: 0,
          missing: 0,
          excluded: 0,
        },
        scenarios: [],
      },
    }).kind).toBe("valid");
  });
});
