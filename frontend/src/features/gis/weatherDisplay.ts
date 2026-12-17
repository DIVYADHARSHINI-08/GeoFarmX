import type {
  WeatherObservation,
  WeatherVariable,
} from "../../api/weather";

export const WEATHER_METADATA = {
  temperature_2m: {
    label: "Temperature",
    unit: "degC",
    displayUnit: "\u00b0C",
    color: "#e58b37",
  },
  precipitation: {
    label: "Precipitation",
    unit: "mm",
    displayUnit: "mm",
    color: "#3478d4",
  },
  relative_humidity_2m: {
    label: "Relative humidity",
    unit: "%",
    displayUnit: "%",
    color: "#119b90",
  },
  wind_speed_10m: {
    label: "Wind speed",
    unit: "km/h",
    displayUnit: "km/h",
    color: "#8265c7",
  },
} as const;

export function validWeatherValue(
  observation: WeatherObservation,
): number | null {
  if (
    observation.value_status !== "present" ||
    observation.temporal_kind !== "forecast" ||
    typeof observation.numeric_value !== "number" ||
    !Number.isFinite(observation.numeric_value)
  ) {
    return null;
  }

  return observation.numeric_value;
}

export function weatherSeries(
  observations: WeatherObservation[],
  variable: WeatherVariable,
): WeatherObservation[] {
  const metadata = WEATHER_METADATA[variable];

  return observations
    .filter(
      (item) =>
        item.variable_code_snapshot === variable &&
        item.unit === metadata.unit &&
        item.temporal_kind === "forecast" &&
        Number.isFinite(Date.parse(item.valid_from)) &&
        Number.isFinite(Date.parse(item.valid_to)),
    )
    .sort(
      (a, b) =>
        Date.parse(a.valid_to) - Date.parse(b.valid_to),
    );
}

export function summarizeWeather(
  observations: WeatherObservation[],
) {
  const values = observations
    .map(validWeatherValue)
    .filter((value): value is number => value !== null);

  return {
    count: observations.length,
    available: values.length,
    missing: observations.length - values.length,

    minimum:
      values.length > 0 ? Math.min(...values) : null,

    maximum:
      values.length > 0 ? Math.max(...values) : null,

    average:
      values.length > 0
        ? values.reduce((sum, value) => sum + value, 0) /
          values.length
        : null,
  };
}

export function rainfallTotal(
  observations: WeatherObservation[],
): number | null {
  if (observations.length === 0) return null;

  const sorted = [...observations].sort(
    (a, b) =>
      Date.parse(a.valid_from) - Date.parse(b.valid_from),
  );

  let previousEnd: number | null = null;
  let total = 0;

  for (const item of sorted) {
    const value = validWeatherValue(item);
    const start = Date.parse(item.valid_from);
    const end = Date.parse(item.valid_to);

    if (
      item.variable_code_snapshot !== "precipitation" ||
      item.unit !== "mm" ||
      value === null ||
      value < 0 ||
      !Number.isFinite(start) ||
      !Number.isFinite(end) ||
      end - start !== 3_600_000 ||
      (previousEnd !== null && start !== previousEnd)
    ) {
      return null;
    }

    total += value;
    previousEnd = end;
  }

  return total;
}

export function formatWeatherValue(
  value: number | null,
): string {
  if (value === null || !Number.isFinite(value)) {
    return "Unavailable";
  }

  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatWeatherTime(
  value: string | null,
): string {
  if (!value) return "Not provided";

  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return "Not provided";
  }

  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    hourCycle: "h23",
  }).format(date) + " UTC";
}
