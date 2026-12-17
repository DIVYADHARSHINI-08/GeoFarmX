import type {
  NDVISummary,
  SatelliteObservation,
} from "../../api/satellite";

export function isFiniteNumber(
  value: unknown,
): value is number {
  return (
    typeof value === "number" &&
    Number.isFinite(value)
  );
}

export function isNDVIValue(
  value: unknown,
): value is number {
  return (
    isFiniteNumber(value) &&
    value >= -1 &&
    value <= 1
  );
}

export function formatNDVI(
  value: unknown,
): string {
  return isNDVIValue(value)
    ? value.toFixed(4)
    : "Unavailable";
}

export function formatPixelFraction(
  fraction: unknown,
): string {
  if (
    !isFiniteNumber(fraction) ||
    fraction < 0 ||
    fraction > 1
  ) {
    return "Unavailable";
  }

  return `${(fraction * 100).toFixed(2)}%`;
}

export function ndviPosition(
  value: number,
): number {
  return ((value + 1) / 2) * 100;
}

export function getUsableNDVISummary(
  observation: SatelliteObservation | undefined,
): NDVISummary | null {
  if (
    !observation ||
    observation.variable_code_snapshot !== "ndvi" ||
    observation.publishable !== true ||
    observation.value_status !== "present" ||
    observation.quality_status === "poor" ||
    !isNDVIValue(observation.numeric_value) ||
    !observation.summary
  ) {
    return null;
  }

  const summary = observation.summary;

  const values = [
    summary.minimum,
    summary.maximum,
    summary.mean,
    summary.median,
    summary.p10,
    summary.p90,
  ];

  if (!values.every(isNDVIValue)) {
    return null;
  }

  if (
    !isFiniteNumber(summary.standard_deviation) ||
    summary.standard_deviation < 0
  ) {
    return null;
  }

  if (
    summary.minimum > summary.mean ||
    summary.mean > summary.maximum ||
    summary.minimum > summary.p10 ||
    summary.p10 > summary.median ||
    summary.median > summary.p90 ||
    summary.p90 > summary.maximum
  ) {
    return null;
  }

  if (
    Math.abs(
      summary.mean - observation.numeric_value,
    ) > 1e-9
  ) {
    return null;
  }

  const fraction = observation.valid_pixel_fraction;

  const minimumFraction =
    observation.minimum_valid_fraction;

  const selected = observation.selected_pixel_count;

  const valid = observation.valid_pixel_count;

  const minimumPixels =
    observation.minimum_valid_pixels;

  if (
    !isFiniteNumber(fraction) ||
    !isFiniteNumber(minimumFraction) ||
    minimumFraction < 0.8 ||
    minimumFraction > 1 ||
    fraction < minimumFraction ||
    fraction > 1 ||
    !isFiniteNumber(selected) ||
    !Number.isInteger(selected) ||
    selected <= 0 ||
    !isFiniteNumber(valid) ||
    !Number.isInteger(valid) ||
    valid < 0 ||
    valid > selected ||
    !isFiniteNumber(minimumPixels) ||
    !Number.isInteger(minimumPixels) ||
    minimumPixels < 9 ||
    valid < minimumPixels
  ) {
    return null;
  }

  if (
    Math.abs(fraction - valid / selected) > 1e-9
  ) {
    return null;
  }

  return summary;
}

function dateTimestamp(
  value: string,
): number | null {
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
    value.startsWith("0000-")
  ) {
    return null;
  }

  const timestamp = Date.parse(
    `${value}T00:00:00Z`,
  );

  if (!Number.isFinite(timestamp)) {
    return null;
  }

  if (
    new Date(timestamp)
      .toISOString()
      .slice(0, 10) !== value
  ) {
    return null;
  }

  return timestamp;
}

export function validateSatelliteDateRange(
  start: string,
  end: string,
): string | null {
  const first = dateTimestamp(start);
  const last = dateTimestamp(end);

  if (first === null || last === null) {
    return "Select valid start and end dates.";
  }

  if (last < first) {
    return "End date must not precede start date.";
  }

  const days =
    (last - first) / 86400000;

  if (days > 90) {
    return "The date range cannot exceed 90 days.";
  }

  return null;
}

export function describeSatelliteStatus(
  status: string,
): string {
  switch (status) {
    case "succeeded":
      return "Acquisition completed";
    case "no_data":
      return "No usable satellite data";
    case "running":
      return "Acquisition running";
    case "queued":
      return "Acquisition queued";
    case "failed":
      return "Acquisition failed";
    default:
      return "Status unavailable";
  }
}

export function formatSatelliteTime(
  value: string | null | undefined,
): string {
  if (!value) {
    return "Unavailable";
  }

  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return "Unavailable";
  }

  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }) + " IST";
}
