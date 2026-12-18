import type {
  ClimateBatch,
  ClimateMetric,
  ClimateMetricKey,
  ClimatePeriod,
  ClimateSummary,
  ClimateTarget,
} from "../../api/climate";

export const CLIMATE_METRICS: {
  key: ClimateMetricKey;
  label: string;
  unit: string;
}[] = [
  {
    key: "total_rainfall_mm",
    label: "Total rainfall",
    unit: "mm",
  },
  {
    key: "mean_temperature_c",
    label: "Mean temperature",
    unit: "\u00b0C",
  },
  {
    key: "minimum_temperature_c",
    label: "Minimum temperature",
    unit: "\u00b0C",
  },
  {
    key: "maximum_temperature_c",
    label: "Maximum temperature",
    unit: "\u00b0C",
  },
  {
    key: "rainy_days",
    label: "Rainy days",
    unit: "days",
  },
  {
    key: "total_precipitation_mm",
    label: "Total precipitation",
    unit: "mm",
  },
  {
    key: "total_solar_radiation_mj_m2",
    label: "Solar radiation",
    unit: "MJ/m\u00b2",
  },
  {
    key: "maximum_wind_speed_kmh",
    label: "Maximum wind speed",
    unit: "km/h",
  },
];

const DAY_MS = 86400000;

function parseDate(value: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return null;
  }

  const time = Date.parse(`${value}T00:00:00Z`);

  if (
    !Number.isFinite(time) ||
    new Date(time).toISOString().slice(0, 10) !== value
  ) {
    return null;
  }

  return time;
}

export function validateClimateDateRange(
  start: string,
  end: string,
  today = new Date().toISOString().slice(0, 10),
): string | null {
  const first = parseDate(start);
  const last = parseDate(end);
  const current = parseDate(today);

  if (
    first === null ||
    last === null ||
    current === null
  ) {
    return "Enter valid historical dates.";
  }

  if (start < "1950-01-01") {
    return "Historical retrieval begins in 1950.";
  }

  if (last < first) {
    return "End date must not precede the start date.";
  }

  if (last >= current) {
    return "Select completed historical dates.";
  }

  if ((last - first) / DAY_MS + 1 > 366) {
    return "The maximum request period is 366 days.";
  }

  return null;
}

export function matchesClimateTarget(
  batch: ClimateBatch,
  target: ClimateTarget,
): boolean {
  return (
    batch.field_boundary_id === target.boundaryId &&
    batch.boundary_version === target.boundaryVersion
  );
}

export function isReadableClimateBatch(
  batch: ClimateBatch,
): boolean {
  return (
    batch.status === "available" ||
    batch.status === "no_data"
  );
}

export function matchesClimateSummary(
  summary: ClimateSummary,
  selected: ClimateBatch,
  target: ClimateTarget,
): boolean {
  const first = parseDate(selected.start_date);
  const last = parseDate(selected.end_date);

  if (first === null || last === null || last < first) {
    return false;
  }

  const days = (last - first) / DAY_MS + 1;

  return (
    matchesClimateTarget(summary.batch, target) &&
    summary.batch.batch_id === selected.batch_id &&
    summary.start_date === selected.start_date &&
    summary.end_date === selected.end_date &&
    summary.timezone === selected.timezone &&
    summary.daily_record_count === days &&
    summary.observation_count === days * 7 &&
    Number.isInteger(summary.valid_observation_count) &&
    Number.isInteger(summary.missing_observation_count) &&
    summary.valid_observation_count >= 0 &&
    summary.missing_observation_count >= 0 &&
    summary.valid_observation_count +
      summary.missing_observation_count ===
      summary.observation_count &&
    Array.isArray(summary.monthly) &&
    Array.isArray(summary.seasonal) &&
    Array.isArray(summary.annual)
  );
}

export function climateMetricValue(
  metric: ClimateMetric | null | undefined,
): number | null {
  if (
    !metric ||
    metric.status !== "complete" ||
    metric.expected_days <= 0 ||
    !Number.isInteger(metric.expected_days) ||
    metric.valid_days !== metric.expected_days ||
    metric.acquired_days !== metric.expected_days ||
    metric.missing_days !== 0 ||
    metric.coverage_fraction !== 1 ||
    typeof metric.value !== "number" ||
    !Number.isFinite(metric.value)
  ) {
    return null;
  }

  const temperature = metric.unit === "degC";

  if (!temperature && metric.value < 0) {
    return null;
  }

  if (
    metric.unit === "days" &&
    (
      !Number.isInteger(metric.value) ||
      metric.value > metric.expected_days
    )
  ) {
    return null;
  }

  return metric.value;
}

export function formatClimateNumber(
  value: number | null,
  unit = "",
): string {
  if (value === null || !Number.isFinite(value)) {
    return "Unavailable";
  }

  const formatted = new Intl.NumberFormat(
    "en-IN",
    {
      maximumFractionDigits: 2,
    },
  ).format(value);

  return unit
    ? `${formatted} ${unit}`
    : formatted;
}

export function climateCoverage(
  valid: number,
  total: number,
): number | null {
  if (
    !Number.isInteger(valid) ||
    !Number.isInteger(total) ||
    total <= 0 ||
    valid < 0 ||
    valid > total
  ) {
    return null;
  }

  return valid / total * 100;
}

export function climateStatusLabel(
  status: string,
): string {
  switch (status) {
    case "complete":
      return "Complete coverage";
    case "partial":
    case "incomplete":
      return "Incomplete coverage";
    case "available":
      return "Available";
    case "no_data":
      return "No data";
    case "failed":
      return "Acquisition failed";
    case "pending":
      return "Pending";
    default:
      return "Unknown status";
  }
}

export function monthLabel(
  value: string,
): string {
  if (!/^\d{4}-\d{2}$/.test(value)) {
    return value;
  }

  const time = parseDate(`${value}-01`);

  if (time === null) {
    return value;
  }

  return new Intl.DateTimeFormat("en-GB", {
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  }).format(new Date(time));
}

export interface ClimateChartPoint {
  label: string;
  displayLabel: string;
  rainfall: number | null;
  minimum: number | null;
  mean: number | null;
  maximum: number | null;
}

export function prepareClimateMonths(
  periods: ClimatePeriod[],
): ClimateChartPoint[] {
  const valid = periods.filter(
    (period) =>
      period.period_type === "monthly" &&
      /^\d{4}-(0[1-9]|1[0-2])$/.test(period.label),
  );

  const counts = new Map<string, number>();

  for (const period of valid) {
    counts.set(
      period.label,
      (counts.get(period.label) ?? 0) + 1,
    );
  }

  return valid
    .filter(
      (period) => counts.get(period.label) === 1,
    )
    .sort(
      (a, b) => a.label.localeCompare(b.label),
    )
    .map((period) => ({
      label: period.label,
      displayLabel: monthLabel(period.label),
      rainfall: climateMetricValue(
        period.metrics.total_rainfall_mm,
      ),
      minimum: climateMetricValue(
        period.metrics.minimum_temperature_c,
      ),
      mean: climateMetricValue(
        period.metrics.mean_temperature_c,
      ),
      maximum: climateMetricValue(
        period.metrics.maximum_temperature_c,
      ),
    }));
}

export function temperatureSegments(
  points: ClimateChartPoint[],
  key: "minimum" | "mean" | "maximum",
): number[][] {
  const segments: number[][] = [];

  let segment: number[] = [];

  let previousMonth: number | null = null;

  points.forEach((point, index) => {
    const [year, month] = point.label
      .split("-")
      .map(Number);

    const monthIndex = year * 12 + month;

    const value = point[key];

    if (
      previousMonth !== null &&
      monthIndex !== previousMonth + 1
    ) {
      if (segment.length > 0) {
        segments.push(segment);
      }

      segment = [];
    }

    if (
      value === null ||
      !Number.isFinite(value)
    ) {
      if (segment.length > 0) {
        segments.push(segment);
      }

      segment = [];
    } else {
      segment.push(index);
    }

    previousMonth = monthIndex;
  });

  if (segment.length > 0) {
    segments.push(segment);
  }

  return segments;
}
