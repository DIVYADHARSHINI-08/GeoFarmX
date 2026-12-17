import type {
  NDVITimeSeriesPoint,
} from "../../api/satellite";

import {
  isNDVIValue,
  isFiniteNumber,
} from "./satelliteDisplay";

export interface ChartPoint {
  observation: NDVITimeSeriesPoint;
  time: number;
  mean: number | null;
  median: number | null;
  p10: number | null;
  p90: number | null;
}

export interface ChartSegment {
  from: {
    time: number;
    value: number;
  };
  to: {
    time: number;
    value: number;
  };
}

export function isUsableTimeSeriesPoint(
  point: NDVITimeSeriesPoint,
): boolean {
  if (
    point.publishable !== true ||
    point.value_status !== "present" ||
    point.quality_status === "poor"
  ) {
    return false;
  }

  const {
    minimum_ndvi: minimum,
    maximum_ndvi: maximum,
    mean_ndvi: mean,
    median_ndvi: median,
    p10,
    p90,
    valid_pixel_fraction: fraction,
    selected_pixel_count: selected,
    valid_pixel_count: valid,
  } = point;

  if (
    !isNDVIValue(minimum) ||
    !isNDVIValue(maximum) ||
    !isNDVIValue(mean) ||
    !isNDVIValue(median) ||
    !isNDVIValue(p10) ||
    !isNDVIValue(p90) ||
    minimum > mean ||
    mean > maximum ||
    minimum > p10 ||
    p10 > median ||
    median > p90 ||
    p90 > maximum
  ) {
    return false;
  }

  if (
    !isFiniteNumber(fraction) ||
    fraction < 0.8 ||
    fraction > 1 ||
    !isFiniteNumber(selected) ||
    !Number.isInteger(selected) ||
    selected <= 0 ||
    !isFiniteNumber(valid) ||
    !Number.isInteger(valid) ||
    valid < 9 ||
    valid > selected ||
    Math.abs(
      fraction - valid / selected,
    ) > 1e-9
  ) {
    return false;
  }

  return true;
}

export function prepareNDVIChartPoints(
  points: NDVITimeSeriesPoint[],
): ChartPoint[] {
  return points
    .map((observation): ChartPoint => {
      const usable =
        isUsableTimeSeriesPoint(
          observation,
        );

      return {
        observation,
        time: Date.parse(
          observation.acquisition_time,
        ),
        mean: usable
          ? observation.mean_ndvi
          : null,
        median: usable
          ? observation.median_ndvi
          : null,
        p10: usable
          ? observation.p10
          : null,
        p90: usable
          ? observation.p90
          : null,
      };
    })
    .filter(
      (point) =>
        Number.isFinite(point.time),
    )
    .sort(
      (first, second) =>
        first.time - second.time ||
        first.observation.scene_id.localeCompare(
          second.observation.scene_id,
        ),
    );
}

export function getNDVIChartSegments(
  points: ChartPoint[],
  metric: "mean" | "median",
): ChartSegment[] {
  const segments: ChartSegment[] = [];

  for (
    let index = 1;
    index < points.length;
    index++
  ) {
    const previous = points[index - 1];

    const current = points[index];

    const first = previous[metric];

    const second = current[metric];

    if (
      first === null ||
      second === null ||
      current.time <= previous.time ||
      previous.observation.processing_version !==
        current.observation.processing_version ||
      previous.observation.collection !==
        current.observation.collection
    ) {
      continue;
    }

    segments.push({
      from: {
        time: previous.time,
        value: first,
      },
      to: {
        time: current.time,
        value: second,
      },
    });
  }

  return segments;
}

export function getNDVITimeDomain(
  points: ChartPoint[],
): [number, number] | null {
  if (points.length === 0) {
    return null;
  }

  const first = points[0].time;

  const last =
    points[points.length - 1].time;

  if (first === last) {
    return [
      first - 86400000,
      last + 86400000,
    ];
  }

  return [first, last];
}
