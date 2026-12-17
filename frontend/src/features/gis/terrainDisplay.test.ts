import {
  describe,
  expect,
  it,
} from "vitest";

import type {
  TerrainObservation,
} from "../../api/terrain";

import {
  usableTerrainValue,
  formatTerrainNumber,
  compassDirection,
  formatCoverage,
  terrainStatusLabel,
  terrainMissingMessage,
  aspectConcentration,
} from "./terrainDisplay";

function observation(
  overrides: Partial<TerrainObservation> = {},
): TerrainObservation {
  return {
    id: "test",
    variable_code_snapshot: "elevation",
    numeric_value: 294.5,
    unit: "m",
    value_status: "present",
    missing_reason: null,
    evidence_type: "derived_indicator",
    temporal_kind: "static",
    spatial_support: "field_aggregate",
    spatial_resolution_m: 30,
    valid_pixel_fraction: 1,
    quality_status: "warning",
    quality_flags: [],
    uncertainty_note: null,
    processing_version: "terrain_metrics_v2",
    summary: {
      count: 100,
      mean: 294.5,
    },
    selected_pixel_count: 100,
    vertical_reference: "EGM2008",
    pixel_selection: "strict_interior_center",
    ...overrides,
  };
}

describe("Terrain Intelligence presentation", () => {
  it("preserves valid elevation", () => {
    expect(
      usableTerrainValue(observation()),
    ).toBe(294.5);
  });

  it("preserves zero elevation", () => {
    expect(
      usableTerrainValue(
        observation({ numeric_value: 0 }),
      ),
    ).toBe(0);
  });

  it("preserves negative elevation", () => {
    expect(
      usableTerrainValue(
        observation({ numeric_value: -10 }),
      ),
    ).toBe(-10);
  });

  it("does not display missing values as zero", () => {
    expect(
      usableTerrainValue(
        observation({
          numeric_value: null,
          value_status: "missing",
          quality_status: "poor",
        }),
      ),
    ).toBeNull();

    expect(
      formatTerrainNumber(null),
    ).toBe("Unavailable");
  });

  it("withholds poor-quality values", () => {
    expect(
      usableTerrainValue(
        observation({
          quality_status: "poor",
        }),
      ),
    ).toBeNull();
  });

  it("rejects nonfinite values", () => {
    expect(
      usableTerrainValue(
        observation({ numeric_value: Infinity }),
      ),
    ).toBeNull();
  });

  it("preserves flat terrain slope", () => {
    expect(
      usableTerrainValue(
        observation({
          variable_code_snapshot: "slope",
          numeric_value: 0,
          unit: "deg",
        }),
      ),
    ).toBe(0);
  });

  it("rejects invalid slope", () => {
    expect(
      usableTerrainValue(
        observation({
          variable_code_snapshot: "slope",
          numeric_value: 91,
          unit: "deg",
        }),
      ),
    ).toBeNull();
  });

  it("preserves north-facing aspect", () => {
    expect(
      usableTerrainValue(
        observation({
          variable_code_snapshot: "aspect",
          numeric_value: 0,
          unit: "deg",
        }),
      ),
    ).toBe(0);

    expect(compassDirection(0)).toBe("N");
  });

  it("handles compass wraparound", () => {
    expect(compassDirection(359)).toBe("N");
    expect(compassDirection(270)).toBe("W");
    expect(compassDirection(90)).toBe("E");
    expect(compassDirection(180)).toBe("S");
  });

  it("rejects invalid aspect", () => {
    expect(compassDirection(360)).toBeNull();
    expect(compassDirection(-10)).toBeNull();
  });

  it("rejects incorrect measurement units", () => {
    expect(
      usableTerrainValue(
        observation({ unit: "km" }),
      ),
    ).toBeNull();
  });

  it("distinguishes zero coverage from missing coverage", () => {
    expect(formatCoverage(0)).toBe("0.0%");
    expect(formatCoverage(1)).toBe("100.0%");
    expect(formatCoverage(null)).toBe("Unavailable");
  });

  it("rejects invalid coverage fractions", () => {
    expect(formatCoverage(1.2)).toBe("Unavailable");
    expect(formatCoverage(-0.1)).toBe("Unavailable");
  });

  it("distinguishes no-data from successful acquisition", () => {
    expect(
      terrainStatusLabel("no_data"),
    ).toBe("No usable terrain data");

    expect(
      terrainStatusLabel("succeeded"),
    ).toBe("Acquisition completed");
  });

  it("explains a field with no selected pixel centres", () => {
    expect(
      terrainMissingMessage([
        observation({
          quality_flags: [
            "field_has_no_selected_dem_pixel_centers",
          ],
        }),
      ]),
    ).toContain("No DEM pixel centres");
  });

  it("preserves directional concentration metadata", () => {
    expect(
      aspectConcentration(
        observation({
          variable_code_snapshot: "aspect",
          numeric_value: 286.68,
          unit: "deg",
          summary: {
            count: 100,
            mean_direction: 286.68,
            resultant_length: 0.306,
          },
        }),
      ),
    ).toContain("0.306");
  });

  it("withholds missing aspect direction", () => {
    expect(
      aspectConcentration(
        observation({
          variable_code_snapshot: "aspect",
          numeric_value: null,
          unit: "deg",
          value_status: "missing",
        }),
      ),
    ).toBe("No reliable mean direction");
  });
});
