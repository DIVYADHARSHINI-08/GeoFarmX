import {
  describe,
  expect,
  test,
} from "vitest";

import type {
  HydrologyTarget,
} from "../../api/hydrology";

import {
  finiteNonnegative,
  validCoverage,
  formatHydrologyCoverage,
  formatHydrologyNumber,
  hydrologyStatusLabel,
  hydrologyStatusMessage,
  hydrologyQualityLabel,
  formatHydrologyDate,
  matchesHydrologyTarget,
} from "./hydrologyDisplay";


const target: HydrologyTarget = {
  farmId: "farm-1",
  fieldId: "field-1",
  boundaryId: "boundary-1",
  boundaryVersion: 1,
};

const matchingResponse = {
  field_id: "field-1",
  field_boundary_id: "boundary-1",
  boundary_version: 1,
};


describe("Hydrological Intelligence presentation", () => {

  test("preserves legitimate zero values", () => {
    expect(finiteNonnegative(0)).toBe(0);

    expect(formatHydrologyNumber(0, "km²"))
      .toBe("0 km²");
  });

  test("withholds missing numeric measurements", () => {
    expect(formatHydrologyNumber(null))
      .toBe("Unavailable");

    expect(formatHydrologyNumber(undefined))
      .toBe("Unavailable");
  });

  test("rejects invalid numeric values", () => {
    expect(finiteNonnegative(-1)).toBeNull();

    expect(finiteNonnegative(NaN)).toBeNull();

    expect(finiteNonnegative(Infinity)).toBeNull();

    expect(finiteNonnegative("10")).toBeNull();
  });

  test("formats real complete field coverage", () => {
    expect(formatHydrologyCoverage(100))
      .toBe("100.0%");
  });

  test("preserves legitimate zero coverage", () => {
    expect(formatHydrologyCoverage(0))
      .toBe("0.0%");
  });

  test("unavailable coverage is not presented as zero", () => {
    expect(formatHydrologyCoverage(null))
      .toBe("Unavailable");
  });

  test("rejects invalid coverage percentages", () => {
    expect(validCoverage(100.01))
      .toBeNull();

    expect(validCoverage(-0.01))
      .toBeNull();

    expect(validCoverage(NaN))
      .toBeNull();
  });

  test("formats source basin area with units", () => {
    expect(formatHydrologyNumber(9054.8, "km²"))
      .toBe("9,054.8 km²");
  });

  test("labels all hydrological analysis states", () => {
    expect(hydrologyStatusLabel("complete"))
      .toBe("Complete watershed coverage");

    expect(hydrologyStatusLabel("partial"))
      .toBe("Partial or unverified coverage");

    expect(hydrologyStatusLabel("no_data"))
      .toBe("No watershed coverage");

    expect(hydrologyStatusLabel("inconsistent"))
      .toBe("Spatial inconsistency detected");

    expect(hydrologyStatusLabel("not_configured"))
      .toBe("Hydrological source unavailable");
  });

  test("distinguishes inactive source and missing coverage", () => {
    expect(hydrologyStatusMessage("not_configured"))
      .toContain("not currently available");

    expect(hydrologyStatusMessage("no_data"))
      .toContain("do not provide");
  });

  test("warns about inconsistent watershed results", () => {
    expect(hydrologyStatusMessage("inconsistent"))
      .toContain("conflict");

    expect(hydrologyStatusMessage("complete"))
      .toBeNull();
  });

  test("accepts the matching registered field response", () => {
    expect(
      matchesHydrologyTarget(
        matchingResponse,
        target,
      ),
    ).toBe(true);
  });

  test("rejects another field response", () => {
    expect(
      matchesHydrologyTarget(
        {
          ...matchingResponse,
          field_id: "field-2",
        },
        target,
      ),
    ).toBe(false);
  });

  test("rejects another boundary response", () => {
    expect(
      matchesHydrologyTarget(
        {
          ...matchingResponse,
          field_boundary_id: "boundary-2",
        },
        target,
      ),
    ).toBe(false);
  });

  test("rejects an obsolete boundary version", () => {
    expect(
      matchesHydrologyTarget(
        {
          ...matchingResponse,
          boundary_version: 2,
        },
        target,
      ),
    ).toBe(false);
  });

  test("preserves scientific limitations and repair flags", () => {
    expect(
      hydrologyQualityLabel(
        "not_flood_risk_prediction",
      ),
    ).toBe("Not a flood-risk prediction");

    expect(
      hydrologyQualityLabel(
        "field_intersects_repaired_basin_geometry",
      ),
    ).toContain("repaired basin geometry");
  });

  test("handles unknown quality flags without fabricating explanations", () => {
    expect(
      hydrologyQualityLabel("new_quality_flag"),
    ).toBe("new quality flag");
  });

  test("handles unavailable or invalid dates", () => {
    expect(formatHydrologyDate(null))
      .toBe("Unavailable");

    expect(formatHydrologyDate("invalid"))
      .toBe("Unavailable");
  });

  test("labels valid provenance dates in UTC", () => {
    expect(
      formatHydrologyDate(
        "2026-12-18T14:17:19+05:30",
      ),
    ).toContain("UTC");
  });

});
