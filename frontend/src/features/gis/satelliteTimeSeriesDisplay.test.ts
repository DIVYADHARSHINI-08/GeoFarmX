import {
  describe,
  expect,
  test,
} from "vitest";

import type {
  NDVITimeSeriesPoint,
} from "../../api/satellite";

import {
  getNDVIChartSegments,
  getNDVITimeDomain,
  prepareNDVIChartPoints,
  isUsableTimeSeriesPoint,
} from "./satelliteTimeSeriesDisplay";

function makePoint(
  id: string,
  days: number,
): NDVITimeSeriesPoint {
  return {
    acquisition_id: id,
    observation_id: `obs-${id}`,
    scene_id: `scene-${id}`,
    collection: "sentinel-2-c1-l2a",
    acquisition_time: new Date(
      Date.UTC(2025, 1, 21) +
        days * 86400000,
    ).toISOString(),
    mean_ndvi: 0.8,
    median_ndvi: 0.8,
    minimum_ndvi: 0.2,
    maximum_ndvi: 0.9,
    p10: 0.6,
    p90: 0.9,
    valid_pixel_fraction: 0.9,
    selected_pixel_count: 100,
    valid_pixel_count: 90,
    quality_status: "warning",
    quality_flags: [],
    value_status: "present",
    missing_reason: null,
    processing_version: "ndvi_processing_v1",
    search_truncated: false,
    publishable: true,
  };
}

describe("Historical NDVI presentation", () => {

  test("accepts usable satellite observations", () => {
    expect(
      isUsableTimeSeriesPoint(
        makePoint("one", 0),
      ),
    ).toBe(true);
  });

  test("sorts observations chronologically", () => {
    const points = prepareNDVIChartPoints([
      makePoint("late", 10),
      makePoint("early", 0),
    ]);

    expect(
      points[0].observation.acquisition_id,
    ).toBe("early");
  });

  test("preserves unavailable observations", () => {
    const missing = makePoint("missing", 0);

    missing.publishable = false;
    missing.mean_ndvi = null;

    const points = prepareNDVIChartPoints([
      missing,
    ]);

    expect(points).toHaveLength(1);

    expect(points[0].mean).toBeNull();
  });

  test("preserves legitimate zero NDVI", () => {
    const observation = makePoint("zero", 0);

    observation.mean_ndvi = 0;
    observation.median_ndvi = 0;
    observation.minimum_ndvi = -0.2;
    observation.maximum_ndvi = 0.2;
    observation.p10 = -0.1;
    observation.p90 = 0.1;

    const points = prepareNDVIChartPoints([
      observation,
    ]);

    expect(points[0].mean).toBe(0);
  });

  test("withholds poor quality observations", () => {
    const observation = makePoint("poor", 0);

    observation.quality_status = "poor";

    expect(
      prepareNDVIChartPoints([
        observation,
      ])[0].mean,
    ).toBeNull();
  });

  test("withholds inadequate pixel coverage", () => {
    const observation = makePoint("low", 0);

    observation.valid_pixel_fraction = 0.3;

    observation.valid_pixel_count = 30;

    expect(
      isUsableTimeSeriesPoint(observation),
    ).toBe(false);
  });

  test("does not connect across missing observations", () => {
    const missing = makePoint("missing", 5);

    missing.publishable = false;

    const points = prepareNDVIChartPoints([
      makePoint("first", 0),
      missing,
      makePoint("last", 10),
    ]);

    expect(
      getNDVIChartSegments(points, "mean"),
    ).toHaveLength(0);
  });

  test("connects adjacent usable observations", () => {
    const points = prepareNDVIChartPoints([
      makePoint("first", 0),
      makePoint("last", 10),
    ]);

    expect(
      getNDVIChartSegments(points, "mean"),
    ).toHaveLength(1);
  });

  test("does not connect different processing versions", () => {
    const second = makePoint("second", 10);

    second.processing_version =
      "ndvi_processing_v2";

    const points = prepareNDVIChartPoints([
      makePoint("first", 0),
      second,
    ]);

    expect(
      getNDVIChartSegments(points, "mean"),
    ).toHaveLength(0);
  });

  test("excludes invalid observation timestamps", () => {
    const observation = makePoint("invalid", 0);

    observation.acquisition_time = "invalid";

    expect(
      prepareNDVIChartPoints([
        observation,
      ]),
    ).toHaveLength(0);
  });

  test("provides a valid single-observation time domain", () => {
    const points = prepareNDVIChartPoints([
      makePoint("single", 0),
    ]);

    const domain = getNDVITimeDomain(
      points,
    );

    expect(domain).not.toBeNull();

    expect(domain![1]).toBeGreaterThan(
      domain![0],
    );
  });

  test("handles an empty time-series", () => {
    expect(
      getNDVITimeDomain([]),
    ).toBeNull();
  });

});
