import { describe, expect, it } from "vitest";

import type {
  AgricultureAcquisition,
  AgricultureObservation,
  AgricultureProvenance,
  AgricultureTarget,
} from "../../api/agriculture";

import { acquisitionPayload } from "../../api/agriculture";

import {
  acquisitionMatches,
  coveragePercent,
  formatAgriculture,
  managementLabel,
  observationMatches,
  provenanceMatches,
  suitabilityValue,
} from "./agricultureDisplay";

const target: AgricultureTarget = {
  farmId: "farm",
  fieldId: "field",
  boundaryId: "boundary",
  boundaryVersion: 1,
};

const acquisition = {
  id: "acquisition",
  field_boundary_id: "boundary",
  source_code: "fao_gaez_v5",
  crop_code: "ALF",
  reference_period: "2001-2020",
  management: "rainfed_low_input",
  climate_model: "AgERA5",
  payload_sha256: "test-digest",
} as AgricultureAcquisition;

const observation = {
  acquisition_id: "acquisition",
  field_boundary_id: "boundary",
  crop_code: "ALF",
  reference_period: "2001-2020",
  management: "rainfed_low_input",
  climate_model: "AgERA5",
  publishable: true,
  suitability_index: 36.11,
} as AgricultureObservation;

const provenance = {
  ...acquisition,
  acquisition_id: "acquisition",
} as unknown as AgricultureProvenance;

describe("Agricultural intelligence display", () => {
  it("preserves a valid suitability index", () => {
    expect(suitabilityValue(observation)).toBe(36.11);
  });

  it("preserves legitimate zero suitability", () => {
    expect(suitabilityValue({
      ...observation,
      suitability_index: 0,
    })).toBe(0);
  });

  it("withholds unpublished data", () => {
    expect(suitabilityValue({
      ...observation,
      publishable: false,
    })).toBeNull();
  });

  it("withholds missing data", () => {
    expect(suitabilityValue({
      ...observation,
      suitability_index: null,
    })).toBeNull();
  });

  it("rejects a suitability index above 100", () => {
    expect(suitabilityValue({
      ...observation,
      suitability_index: 101,
    })).toBeNull();
  });

  it("rejects a nonfinite suitability index", () => {
    expect(suitabilityValue({
      ...observation,
      suitability_index: NaN,
    })).toBeNull();
  });

  it("converts a valid coverage fraction", () => {
    expect(coveragePercent(1)).toBe(100);
  });

  it("preserves zero coverage", () => {
    expect(coveragePercent(0)).toBe(0);
  });

  it("rejects excessive coverage", () => {
    expect(coveragePercent(1.1)).toBeNull();
  });

  it("formats missing values without inventing zero", () => {
    expect(formatAgriculture(null)).toBe("Unavailable");
  });

  it("accepts the registered acquisition boundary", () => {
    expect(acquisitionMatches(acquisition, target)).toBe(true);
  });

  it("rejects a different acquisition boundary", () => {
    expect(acquisitionMatches({
      ...acquisition,
      field_boundary_id: "different",
    }, target)).toBe(false);
  });

  it("accepts matching observation identity", () => {
    expect(observationMatches(observation, acquisition)).toBe(true);
  });

  it("rejects mismatched crop identity", () => {
    expect(observationMatches({
      ...observation,
      crop_code: "SOY",
    }, acquisition)).toBe(false);
  });

  it("accepts matching provenance", () => {
    expect(provenanceMatches(provenance, acquisition)).toBe(true);
  });

  it("rejects a mismatched manifest checksum", () => {
    expect(provenanceMatches({
      ...provenance,
      payload_sha256: "different",
    }, acquisition)).toBe(false);
  });

  it("requires explicit coordinate sharing consent", () => {
    expect(() => acquisitionPayload("ALF", false)).toThrow();
  });

  it("creates an explicitly consented acquisition request", () => {
    expect(acquisitionPayload("ALF", true)).toHaveProperty(
      "provider_coordinate_sharing_confirmed",
      true,
    );
  });

  it("preserves scenario interpretation", () => {
    expect(managementLabel("rainfed_low_input")).toBe(
      "Rainfed, low input",
    );
  });
});
