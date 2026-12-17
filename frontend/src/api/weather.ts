import { apiClient } from "./client";

export const WEATHER_VARIABLES = [
  "temperature_2m",
  "precipitation",
  "relative_humidity_2m",
  "wind_speed_10m",
] as const;

export type WeatherVariable =
  (typeof WEATHER_VARIABLES)[number];

export interface WeatherTarget {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

export interface WeatherAcquisition {
  id: string;
  field_boundary_id: string;
  source_code_snapshot: string;
  provider_snapshot: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  payload_sha256: string | null;
  error_code: string | null;
}

export interface WeatherObservation {
  id: string;
  variable_code_snapshot: string;
  numeric_value: number | null;
  unit: string | null;
  native_unit: string | null;
  value_status: string;
  missing_reason: string | null;
  evidence_type: string;
  temporal_kind: string;
  valid_from: string;
  valid_to: string;
  issued_at: string | null;
  spatial_support: string;
  quality_status: string;
  uncertainty_note: string | null;
}

function endpoint(target: WeatherTarget): string {
  return (
    `/farms/${encodeURIComponent(target.farmId)}` +
    `/fields/${encodeURIComponent(target.fieldId)}` +
    "/location/intelligence/weather/acquisitions"
  );
}

function options(
  target: WeatherTarget,
  signal?: AbortSignal,
) {
  return {
    params: {
      boundary_version: target.boundaryVersion,
    },
    signal,
  };
}

function validateAcquisition(
  acquisition: WeatherAcquisition,
  target: WeatherTarget,
): WeatherAcquisition {
  if (
    !acquisition.id ||
    acquisition.field_boundary_id !== target.boundaryId
  ) {
    throw new Error("Weather acquisition boundary mismatch.");
  }

  return acquisition;
}

export async function getWeatherAcquisitions(
  target: WeatherTarget,
  signal?: AbortSignal,
): Promise<WeatherAcquisition[]> {
  const response = await apiClient.get<WeatherAcquisition[]>(
    endpoint(target),
    options(target, signal),
  );

  if (!Array.isArray(response.data)) {
    throw new Error("Invalid acquisition history.");
  }

  return response.data.map((item) =>
    validateAcquisition(item, target),
  );
}

export async function acquireWeather(
  target: WeatherTarget,
  forecastDays: 1 | 2 | 3,
  coordinateSharingConfirmed: boolean,
): Promise<WeatherAcquisition> {
  if (!coordinateSharingConfirmed) {
    throw new Error("Coordinate sharing confirmation required.");
  }

  const response = await apiClient.post<WeatherAcquisition>(
    endpoint(target),
    {
      forecast_days: forecastDays,
      variables: [...WEATHER_VARIABLES],
      provider_coordinate_sharing_confirmed: true,
    },
    options(target),
  );

  return validateAcquisition(response.data, target);
}

export async function getWeatherObservations(
  target: WeatherTarget,
  acquisitionId: string,
  signal?: AbortSignal,
): Promise<WeatherObservation[]> {
  const response = await apiClient.get<WeatherObservation[]>(
    `${endpoint(target)}/${encodeURIComponent(acquisitionId)}/observations`,
    options(target, signal),
  );

  if (!Array.isArray(response.data)) {
    throw new Error("Invalid weather observation response.");
  }

  return response.data;
}
