import type {
  TerrainObservation,
} from "../../api/terrain";

export function finiteNumber(
  value: unknown,
): number | null {
  return typeof value === "number" &&
    Number.isFinite(value)
    ? value
    : null;
}

export function usableTerrainValue(
  observation?: TerrainObservation,
): number | null {
  if (
    !observation ||
    observation.value_status !== "present" ||
    observation.quality_status === "poor"
  ) {
    return null;
  }

  const value = finiteNumber(
    observation.numeric_value,
  );

  if (value === null) {
    return null;
  }

  switch (observation.variable_code_snapshot) {
    case "elevation":
      return observation.unit === "m"
        ? value
        : null;

    case "slope":
      return observation.unit === "deg" &&
        value >= 0 &&
        value <= 90
        ? value
        : null;

    case "aspect":
      return observation.unit === "deg" &&
        value >= 0 &&
        value < 360
        ? value
        : null;

    default:
      return null;
  }
}

export function formatTerrainNumber(
  value: unknown,
  unit = "",
): string {
  const numeric = finiteNumber(value);

  if (numeric === null) {
    return "Unavailable";
  }

  const formatted = new Intl.NumberFormat(
    "en-IN",
    {
      maximumFractionDigits: 2,
    },
  ).format(numeric);

  return unit
    ? `${formatted} ${unit}`
    : formatted;
}

export function compassDirection(
  value: unknown,
): string | null {
  const degrees = finiteNumber(value);

  if (
    degrees === null ||
    degrees < 0 ||
    degrees >= 360
  ) {
    return null;
  }

  const directions = [
    "N", "NE", "E", "SE",
    "S", "SW", "W", "NW",
  ];

  return directions[
    Math.round(degrees / 45) % 8
  ];
}

export function formatCoverage(
  value: unknown,
): string {
  const fraction = finiteNumber(value);

  if (
    fraction === null ||
    fraction < 0 ||
    fraction > 1
  ) {
    return "Unavailable";
  }

  return `${(fraction * 100).toFixed(1)}%`;
}

export function terrainStatusLabel(
  status: string,
): string {
  switch (status) {
    case "succeeded":
      return "Acquisition completed";

    case "no_data":
      return "No usable terrain data";

    case "failed":
      return "Acquisition failed";

    case "running":
      return "Acquisition running";

    case "queued":
      return "Acquisition queued";

    default:
      return "Unknown acquisition status";
  }
}

export function terrainMissingMessage(
  observations: TerrainObservation[],
): string {
  const flags = new Set(
    observations.flatMap(
      (item) => item.quality_flags ?? [],
    ),
  );

  if (
    flags.has(
      "field_has_no_selected_dem_pixel_centers",
    )
  ) {
    return (
      "No DEM pixel centres fall strictly inside " +
      "this field. Its size or position relative " +
      "to the native raster grid prevents reliable " +
      "field-aggregate terrain statistics."
    );
  }

  return (
    "Usable terrain estimates are unavailable " +
    "for this acquisition. Original source " +
    "data and quality information are retained."
  );
}

export function aspectConcentration(
  observation?: TerrainObservation,
): string {
  if (usableTerrainValue(observation) === null) {
    return "No reliable mean direction";
  }

  const value = finiteNumber(
    observation?.summary?.resultant_length,
  );

  if (
    value === null ||
    value < 0 ||
    value > 1
  ) {
    return "Directional concentration unavailable";
  }

  return (
    `Mean resultant length: ${value.toFixed(3)}. ` +
    "Values closer to zero indicate greater " +
    "directional variation."
  );
}
