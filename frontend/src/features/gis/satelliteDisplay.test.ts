import {
  describe,
  expect,
  test,
} from "vitest";

import type {
  SatelliteObservation,
} from "../../api/satellite";

import {
  describeSatelliteStatus,
  formatNDVI,
  formatPixelFraction,
  getUsableNDVISummary,
  ndviPosition,
  validateSatelliteDateRange,
} from "./satelliteDisplay";


function makeObservation(): SatelliteObservation {
  return {
    id: "test-observation",
    variable_code_snapshot: "ndvi",
    numeric_value: 0.8,
    unit: "1",
    value_status: "present",
    missing_reason: null,
    evidence_type: "derived_indicator",
    temporal_kind: "observation",
    spatial_support: "field_aggregate",
    spatial_resolution_m: 10,
    valid_from: "2025-02-21T05:26:25Z",
    valid_to: "2025-02-21T05:26:25Z",
    valid_pixel_fraction: 0.9,
    quality_status: "warning",
    quality_flags: ["satellite_derived_indicator"],
    uncertainty_note: null,
    processing_version: "ndvi_processing_v1",
    scene_id: "test-scene",
    collection: "sentinel-2-c1-l2a",
    acquisition_time: "2025-02-21T05:26:25Z",
    scene_cloud_cover: 1,
    selected_pixel_count: 100,
    valid_pixel_count: 90,
    excluded_pixel_count: 10,
    minimum_valid_fraction: 0.8,
    minimum_valid_pixels: 9,
    classification_resolution_m: 20,
    scl_resampling: "nearest",
    pixel_selection: "strict_interior_center",
    search_truncated: false,
    adapter_version: "sentinel2_collection1_v1",
    analysis_status: "succeeded",
    publishable: true,
    summary: {
      minimum: 0.2,
      maximum: 0.9,
      mean: 0.8,
      median: 0.8,
      standard_deviation: 0.1,
      p10: 0.6,
      p90: 0.9,
    },
    ndvi_map_available: true,
    attribution: "Synthetic test data",
  };
}

describe("Satellite Intelligence presentation", () => {

  test("formats positive NDVI", () => {
    expect(formatNDVI(0.7383487)).toBe("0.7383");
  });

  test("preserves legitimate zero NDVI", () => {
    expect(formatNDVI(0)).toBe("0.0000");
  });

  test("preserves negative NDVI", () => {
    expect(formatNDVI(-0.3)).toBe("-0.3000");
  });

  test("rejects missing NDVI", () => {
    expect(formatNDVI(null)).toBe("Unavailable");
  });

  test("rejects out-of-range NDVI", () => {
    expect(formatNDVI(1.5)).toBe("Unavailable");
  });

  test("formats valid pixel fraction", () => {
    expect(
      formatPixelFraction(0.9983517),
    ).toBe("99.84%");
  });

  test("preserves zero valid coverage", () => {
    expect(formatPixelFraction(0)).toBe("0.00%");
  });

  test("rejects invalid coverage", () => {
    expect(
      formatPixelFraction(1.5),
    ).toBe("Unavailable");
  });

  test("preserves valid NDVI summary", () => {
    const observation = makeObservation();

    expect(
      getUsableNDVISummary(observation)?.mean,
    ).toBe(0.8);
  });

  test("withholds nonpublishable observations", () => {
    const observation = makeObservation();

    observation.publishable = false;

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("withholds poor quality observations", () => {
    const observation = makeObservation();

    observation.quality_status = "poor";

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("withholds insufficient coverage", () => {
    const observation = makeObservation();

    observation.valid_pixel_fraction = 0.3;

    observation.valid_pixel_count = 30;

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("rejects inconsistent pixel coverage", () => {
    const observation = makeObservation();

    observation.valid_pixel_count = 95;

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("rejects inconsistent mean NDVI", () => {
    const observation = makeObservation();

    observation.numeric_value = 0.4;

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("rejects invalid NDVI quantiles", () => {
    const observation = makeObservation();

    if (observation.summary) {
      observation.summary.p10 = 0.89;
    }

    expect(
      getUsableNDVISummary(observation),
    ).toBeNull();
  });

  test("accepts a valid date range", () => {
    expect(
      validateSatelliteDateRange(
        "2025-02-21",
        "2025-03-01",
      ),
    ).toBeNull();
  });

  test("rejects reversed dates", () => {
    expect(
      validateSatelliteDateRange(
        "2025-03-01",
        "2025-02-21",
      ),
    ).not.toBeNull();
  });

  test("rejects excessive date ranges", () => {
    expect(
      validateSatelliteDateRange(
        "2025-01-01",
        "2025-12-31",
      ),
    ).not.toBeNull();
  });

  test("rejects impossible calendar dates", () => {
    expect(
      validateSatelliteDateRange(
        "2025-02-30",
        "2025-03-01",
      ),
    ).not.toBeNull();
  });

  test("preserves the full NDVI scale", () => {
    expect(ndviPosition(-1)).toBe(0);
    expect(ndviPosition(0)).toBe(50);
    expect(ndviPosition(1)).toBe(100);
  });

  test("describes no-data acquisitions", () => {
    expect(
      describeSatelliteStatus("no_data"),
    ).toBe("No usable satellite data");
  });

});
