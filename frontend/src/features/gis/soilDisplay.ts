import type { SoilObservation } from "../../api/soil";

export const SOIL_PROPERTIES = [
  { code: "phh2o", name: "Soil pH" },
  { code: "soc", name: "Organic carbon" },
  { code: "nitrogen", name: "Total nitrogen" },
  { code: "sand", name: "Sand" },
  { code: "silt", name: "Silt" },
  { code: "clay", name: "Clay" },
] as const;

export function isFiniteNumber(
  value: unknown,
): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function isSuspiciousZeroBatch(
  observations: SoilObservation[],
): boolean {
  return SOIL_PROPERTIES.every(({ code }) => {
    const observation = observations.find(
      (item) => item.variable_code_snapshot === code,
    );

    return (
      observation?.value_status === "present" &&
      observation.numeric_value === 0
    );
  });
}

export function formatSoilValue(
  observation: SoilObservation | undefined,
  withheld = false,
): string {
  if (
    withheld ||
    !observation ||
    observation.value_status !== "present" ||
    observation.quality_status === "poor" ||
    !isFiniteNumber(observation.numeric_value)
  ) {
    return "Unavailable";
  }

  return [
    observation.numeric_value.toLocaleString(
      undefined,
      { maximumFractionDigits: 2 },
    ),
    observation.unit,
  ].filter(Boolean).join(" ");
}

export function predictionInterval(
  observation: SoilObservation | undefined,
  withheld = false,
): string | null {
  if (
    withheld ||
    !observation ||
    observation.value_status !== "present" ||
    observation.quality_status === "poor" ||
    observation.interval_valid !== true ||
    !isFiniteNumber(observation.lower_quantile) ||
    !isFiniteNumber(observation.median) ||
    !isFiniteNumber(observation.upper_quantile) ||
    observation.lower_quantile > observation.median ||
    observation.median > observation.upper_quantile
  ) {
    return null;
  }

  return (
    `${observation.lower_quantile} – ` +
    `${observation.upper_quantile} ` +
    (observation.unit ?? "")
  ).trim();
}

export function getTextureComposition(
  observations: SoilObservation[],
) {
  if (isSuspiciousZeroBatch(observations)) {
    return null;
  }

  const codes = ["sand", "silt", "clay"] as const;

  const entries = [];

  for (const code of codes) {
    const item = observations.find(
      (observation) =>
        observation.variable_code_snapshot === code,
    );

    if (
      !item ||
      item.value_status !== "present" ||
      item.quality_status === "poor" ||
      item.primary_statistic !== "mean" ||
      item.texture_composition_valid !== true ||
      !isFiniteNumber(item.numeric_value) ||
      item.numeric_value < 0 ||
      item.numeric_value > 100
    ) {
      return null;
    }

    entries.push({
      code,
      value: item.numeric_value,
    });
  }

  const total = entries.reduce(
    (sum, entry) => sum + entry.value,
    0,
  );

  if (Math.abs(total - 100) > 1 + 1e-9) {
    return null;
  }

  return { entries, total };
}

export function describeSoilStatus(status: string): string {
  switch (status) {
    case "succeeded":
      return "Predictions retrieved";
    case "no_data":
      return "No usable soil data";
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
