import { describe, expect, it } from "vitest";

import type { SoilObservation } from "../../api/soil";

import {
  SOIL_PROPERTIES,
  formatSoilValue,
  getTextureComposition,
  isSuspiciousZeroBatch,
  predictionInterval,
} from "./soilDisplay";

function observation(
  code: string,
  value: number | null,
  overrides: Partial<SoilObservation> = {},
): SoilObservation {
  return {
    id: code,
    variable_code_snapshot: code,
    numeric_value: value,
    unit: "%",
    native_unit: "g/kg",
    value_status: value === null ? "missing" : "present",
    missing_reason: null,
    evidence_type: "model_prediction",
    temporal_kind: "static",
    spatial_support: "grid_cell",
    spatial_resolution_m: 250,
    quality_status: "warning",
    quality_flags: [],
    uncertainty_note: null,
    depth: "0-5cm",
    depth_top_cm: 0,
    depth_bottom_cm: 5,
    primary_statistic: "mean",
    median: 20,
    mean: value,
    lower_quantile: 10,
    upper_quantile: 40,
    interval_valid: true,
    texture_total: 100,
    texture_composition_valid: true,
    ...overrides,
  };
}

describe("Soil Intelligence presentation", () => {
  it("preserves legitimate individual zero values", () => {
    expect(
      formatSoilValue(observation("soc", 0)),
    ).toBe("0 %");
  });

  it("does not display missing values as zero", () => {
    expect(
      formatSoilValue(observation("phh2o", null)),
    ).toBe("Unavailable");
  });

  it("withholds poor-quality values", () => {
    expect(
      formatSoilValue(
        observation("phh2o", 0, {
          quality_status: "poor",
        }),
      ),
    ).toBe("Unavailable");
  });

  it("detects suspicious all-zero observations", () => {
    const values = SOIL_PROPERTIES.map(({ code }) =>
      observation(code, 0),
    );

    expect(isSuspiciousZeroBatch(values)).toBe(true);
    expect(getTextureComposition(values)).toBeNull();
  });

  it("preserves valid mean texture composition", () => {
    const result = getTextureComposition([
      observation("sand", 44.9),
      observation("silt", 25.3),
      observation("clay", 29.9),
    ]);

    expect(result?.total).toBeCloseTo(100.1);
    expect(result?.entries[0].value).toBe(44.9);
  });

  it("rejects inconsistent texture composition", () => {
    expect(
      getTextureComposition([
        observation("sand", 46.1),
        observation("silt", 18.2),
        observation("clay", 20.4),
      ]),
    ).toBeNull();
  });

  it("rejects texture flagged as inconsistent by the backend", () => {
    expect(
      getTextureComposition([
        observation("sand", 40, {
          texture_composition_valid: false,
        }),
        observation("silt", 30),
        observation("clay", 30),
      ]),
    ).toBeNull();
  });

  it("rejects median-based texture composition", () => {
    expect(
      getTextureComposition([
        observation("sand", 40, {
          primary_statistic: "Q0.5",
        }),
        observation("silt", 30),
        observation("clay", 30),
      ]),
    ).toBeNull();
  });

  it("preserves ordered prediction quantiles", () => {
    expect(
      predictionInterval(observation("sand", 30)),
    ).toBe("10 – 40 %");
  });

  it("rejects invalid prediction quantiles", () => {
    expect(
      predictionInterval(
        observation("sand", 30, {
          lower_quantile: 50,
        }),
      ),
    ).toBeNull();
  });

  it("withholds estimates and intervals for unavailable coverage", () => {
    const item = observation("sand", 30);

    expect(formatSoilValue(item, true)).toBe("Unavailable");
    expect(predictionInterval(item, true)).toBeNull();
  });
});
