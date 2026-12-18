import {
  describe,
  expect,
  test,
} from "vitest";

import type {
  ClimateBatch,
  ClimateMetric,
  ClimateTarget,
} from "../../api/climate";

import type {
  ClimateChartPoint,
} from "./climateDisplay";

import {
  climateCoverage,
  climateMetricValue,
  climateStatusLabel,
  formatClimateNumber,
  isReadableClimateBatch,
  matchesClimateTarget,
  monthLabel,
  temperatureSegments,
  validateClimateDateRange,
} from "./climateDisplay";

function metric(
  overrides: Partial<ClimateMetric> = {},
): ClimateMetric {
  return {
    value: 975.6,
    unit: "mm",
    status: "complete",
    model: "era5",
    source_variable: "rain_sum",
    aggregation_method: "sum",
    expected_days: 365,
    acquired_days: 365,
    valid_days: 365,
    missing_days: 0,
    coverage_fraction: 1,
    ...overrides,
  };
}

function point(
  month: string,
  value: number | null,
): ClimateChartPoint {
  return {
    label: month,
    displayLabel: month,
    rainfall: null,
    minimum: value,
    mean: value,
    maximum: value,
  };
}

const target: ClimateTarget = {
  farmId: "farm-1",
  fieldId: "field-1",
  boundaryId: "boundary-1",
  boundaryVersion: 1,
};

const batch: ClimateBatch = {
  batch_id: "batch-1",
  field_boundary_id: "boundary-1",
  boundary_version: 1,
  start_date: "2025-01-01",
  end_date: "2025-12-31",
  timezone: "Asia/Kolkata",
  status: "available",
  sources: [],
  limitations: [],
};

describe("Historical climate display", () => {
  test("accepts complete historical statistics", () => {
    expect(
      climateMetricValue(metric()),
    ).toBe(975.6);
  });

  test("preserves zero rainfall", () => {
    expect(
      climateMetricValue(
        metric({ value: 0 }),
      ),
    ).toBe(0);
  });

  test("preserves negative temperature", () => {
    expect(
      climateMetricValue(
        metric({
          value: -5,
          unit: "degC",
        }),
      ),
    ).toBe(-5);
  });

  test("rejects negative rainfall", () => {
    expect(
      climateMetricValue(
        metric({ value: -1 }),
      ),
    ).toBeNull();
  });

  test("withholds incomplete statistics", () => {
    expect(
      climateMetricValue(
        metric({
          status: "incomplete",
        }),
      ),
    ).toBeNull();
  });

  test("withholds insufficient valid days", () => {
    expect(
      climateMetricValue(
        metric({
          valid_days: 364,
        }),
      ),
    ).toBeNull();
  });

  test("withholds missing values", () => {
    expect(
      climateMetricValue(
        metric({ value: null }),
      ),
    ).toBeNull();
  });

  test("rejects nonfinite statistics", () => {
    expect(
      climateMetricValue(
        metric({ value: Infinity }),
      ),
    ).toBeNull();
  });

  test("rejects impossible rainy day count", () => {
    expect(
      climateMetricValue(
        metric({
          unit: "days",
          value: 366,
        }),
      ),
    ).toBeNull();
  });

  test("calculates complete coverage", () => {
    expect(
      climateCoverage(2555, 2555),
    ).toBe(100);
  });

  test("rejects impossible coverage", () => {
    expect(
      climateCoverage(2556, 2555),
    ).toBeNull();
  });

  test("preserves unavailable formatting", () => {
    expect(
      formatClimateNumber(null),
    ).toBe("Unavailable");
  });

  test("formats valid zero", () => {
    expect(
      formatClimateNumber(0, "mm"),
    ).toBe("0 mm");
  });

  test("accepts matching boundary", () => {
    expect(
      matchesClimateTarget(batch, target),
    ).toBe(true);
  });

  test("rejects different boundary version", () => {
    expect(
      matchesClimateTarget(
        batch,
        {
          ...target,
          boundaryVersion: 2,
        },
      ),
    ).toBe(false);
  });

  test("rejects different field boundary", () => {
    expect(
      matchesClimateTarget(
        batch,
        {
          ...target,
          boundaryId: "boundary-2",
        },
      ),
    ).toBe(false);
  });

  test("accepts readable acquisition", () => {
    expect(
      isReadableClimateBatch(batch),
    ).toBe(true);
  });

  test("rejects failed acquisition for display", () => {
    expect(
      isReadableClimateBatch({
        ...batch,
        status: "failed",
      }),
    ).toBe(false);
  });

  test("accepts complete historical year", () => {
    expect(
      validateClimateDateRange(
        "2025-01-01",
        "2025-12-31",
        "2026-01-01",
      ),
    ).toBeNull();
  });

  test("accepts leap year date range", () => {
    expect(
      validateClimateDateRange(
        "2024-01-01",
        "2024-12-31",
        "2026-01-01",
      ),
    ).toBeNull();
  });

  test("rejects more than 366 days", () => {
    expect(
      validateClimateDateRange(
        "2024-01-01",
        "2025-01-01",
        "2026-01-01",
      ),
    ).not.toBeNull();
  });

  test("rejects invalid calendar date", () => {
    expect(
      validateClimateDateRange(
        "2025-02-30",
        "2025-03-10",
        "2026-01-01",
      ),
    ).not.toBeNull();
  });

  test("rejects future dates", () => {
    expect(
      validateClimateDateRange(
        "2026-01-01",
        "2026-01-05",
        "2026-01-01",
      ),
    ).not.toBeNull();
  });

  test("rejects reversed dates", () => {
    expect(
      validateClimateDateRange(
        "2025-12-31",
        "2025-01-01",
        "2026-01-01",
      ),
    ).not.toBeNull();
  });

  test("rejects dates before supported coverage", () => {
    expect(
      validateClimateDateRange(
        "1949-01-01",
        "1949-12-31",
        "2026-01-01",
      ),
    ).not.toBeNull();
  });

  test("does not connect missing temperature values", () => {
    expect(
      temperatureSegments(
        [
          point("2025-01", 25),
          point("2025-02", null),
          point("2025-03", 30),
        ],
        "mean",
      ),
    ).toEqual([[0], [2]]);
  });

  test("does not connect missing calendar months", () => {
    expect(
      temperatureSegments(
        [
          point("2025-01", 25),
          point("2025-03", 30),
        ],
        "mean",
      ),
    ).toEqual([[0], [1]]);
  });

  test("connects consecutive months", () => {
    expect(
      temperatureSegments(
        [
          point("2025-12", 25),
          point("2026-01", 26),
        ],
        "mean",
      ),
    ).toEqual([[0, 1]]);
  });

  test("formats month labels", () => {
    expect(
      monthLabel("2025-10"),
    ).toBe("Oct 25");
  });

  test("labels incomplete coverage accurately", () => {
    expect(
      climateStatusLabel("partial"),
    ).toBe("Incomplete coverage");
  });
});
