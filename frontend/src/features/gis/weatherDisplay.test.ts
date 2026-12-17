import {
  describe,
  expect,
  it,
} from "vitest";

import type {
  WeatherObservation,
} from "../../api/weather";

import {
  validWeatherValue,
  weatherSeries,
  summarizeWeather,
  rainfallTotal,
  formatWeatherValue,
  formatWeatherTime,
} from "./weatherDisplay";

function observation(
  changes: Partial<WeatherObservation> = {},
): WeatherObservation {
  return {
    id: "test-observation",
    variable_code_snapshot: "temperature_2m",
    numeric_value: 25,
    unit: "degC",
    native_unit: "\u00b0C",
    value_status: "present",
    missing_reason: null,
    evidence_type: "model_prediction",
    temporal_kind: "forecast",
    valid_from: "2026-12-17T06:00:00Z",
    valid_to: "2026-12-17T06:00:00Z",
    issued_at: null,
    spatial_support: "point_sample",
    quality_status: "unknown",
    uncertainty_note: "Test fixture",
    ...changes,
  };
}

describe("Weather Intelligence display", () => {
  it("preserves valid numeric values", () => {
    expect(validWeatherValue(observation())).toBe(25);
  });

  it("preserves zero precipitation", () => {
    expect(
      validWeatherValue(
        observation({
          numeric_value: 0,
        }),
      ),
    ).toBe(0);
  });

  it("does not convert missing values into zero", () => {
    expect(
      validWeatherValue(
        observation({
          numeric_value: null,
          value_status: "missing",
        }),
      ),
    ).toBeNull();
  });

  it("rejects nonfinite values", () => {
    expect(
      validWeatherValue(
        observation({
          numeric_value: Number.NaN,
        }),
      ),
    ).toBeNull();
  });

  it("excludes incompatible units", () => {
    expect(
      weatherSeries(
        [observation({ unit: "degF" })],
        "temperature_2m",
      ),
    ).toHaveLength(0);
  });

  it("calculates weather statistics", () => {
    const result = summarizeWeather([
      observation({ numeric_value: 20 }),
      observation({ numeric_value: 30 }),
    ]);

    expect(result.minimum).toBe(20);
    expect(result.maximum).toBe(30);
    expect(result.average).toBe(25);
  });

  it("preserves missing observation counts", () => {
    const result = summarizeWeather([
      observation(),
      observation({
        numeric_value: null,
        value_status: "missing",
      }),
    ]);

    expect(result.count).toBe(2);
    expect(result.available).toBe(1);
    expect(result.missing).toBe(1);
  });

  it("calculates contiguous rainfall totals", () => {
    const total = rainfallTotal([
      observation({
        variable_code_snapshot: "precipitation",
        unit: "mm",
        numeric_value: 2,
        valid_from: "2026-12-17T06:00:00Z",
        valid_to: "2026-12-17T07:00:00Z",
      }),
      observation({
        variable_code_snapshot: "precipitation",
        unit: "mm",
        numeric_value: 3,
        valid_from: "2026-12-17T07:00:00Z",
        valid_to: "2026-12-17T08:00:00Z",
      }),
    ]);

    expect(total).toBe(5);
  });

  it("rejects rainfall totals with missing values", () => {
    expect(
      rainfallTotal([
        observation({
          variable_code_snapshot: "precipitation",
          unit: "mm",
          numeric_value: null,
          value_status: "missing",
          valid_to: "2026-12-17T07:00:00Z",
        }),
      ]),
    ).toBeNull();
  });

  it("rejects overlapping rainfall periods", () => {
    const item = observation({
      variable_code_snapshot: "precipitation",
      unit: "mm",
      numeric_value: 2,
      valid_to: "2026-12-17T07:00:00Z",
    });

    expect(
      rainfallTotal([item, item]),
    ).toBeNull();
  });

  it("does not invent forecast issue times", () => {
    expect(formatWeatherTime(null)).toBe("Not provided");
  });

  it("displays unavailable values correctly", () => {
    expect(formatWeatherValue(null)).toBe("Unavailable");
  });
});
