import type {
  HydrologyResponse,
  HydrologyStatus,
  HydrologyTarget,
} from "../../api/hydrology";

export function finiteNonnegative(
  value: unknown,
): number | null {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0
  )
    ? value
    : null;
}

export function validCoverage(
  value: unknown,
): number | null {
  const numeric = finiteNonnegative(value);

  return numeric !== null && numeric <= 100
    ? numeric
    : null;
}

export function formatHydrologyCoverage(
  value: unknown,
): string {
  const numeric = validCoverage(value);

  return numeric === null
    ? "Unavailable"
    : `${numeric.toFixed(1)}%`;
}

export function formatHydrologyNumber(
  value: unknown,
  unit = "",
): string {
  const numeric = finiteNonnegative(value);

  if (numeric === null) {
    return "Unavailable";
  }

  const formatted = new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(numeric);

  return unit
    ? `${formatted} ${unit}`
    : formatted;
}

export function hydrologyStatusLabel(
  status: HydrologyStatus,
): string {
  switch (status) {
    case "complete":
      return "Complete watershed coverage";
    case "partial":
      return "Partial or unverified coverage";
    case "no_data":
      return "No watershed coverage";
    case "inconsistent":
      return "Spatial inconsistency detected";
    case "not_configured":
      return "Hydrological source unavailable";
  }
}

export function hydrologyStatusMessage(
  status: HydrologyStatus,
): string | null {
  switch (status) {
    case "complete":
      return null;

    case "partial":
      return (
        "Some coverage or hierarchy information " +
        "is incomplete. Review the reported results."
      );

    case "no_data":
      return (
        "The approved datasets do not provide " +
        "watershed coverage for this field."
      );

    case "inconsistent":
      return (
        "The dataset contains a spatial or hierarchy " +
        "conflict. Do not interpret these results as " +
        "a confirmed watershed classification."
      );

    case "not_configured":
      return (
        "Approved compatible hydrological datasets " +
        "are not currently available."
      );
  }
}

export function matchesHydrologyTarget(
  response: Pick<
    HydrologyResponse,
    | "field_id"
    | "field_boundary_id"
    | "boundary_version"
  >,
  target: HydrologyTarget,
): boolean {
  return (
    response.field_id === target.fieldId &&
    response.field_boundary_id === target.boundaryId &&
    response.boundary_version === target.boundaryVersion
  );
}

export function hydrologyQualityLabel(
  flag: string,
): string {
  const labels: Record<string, string> = {
    historical_hydrological_boundaries:
      "Historical watershed boundaries",

    not_direct_water_availability_measurement:
      "Not a direct water availability measurement",

    not_groundwater_assessment:
      "Not a groundwater assessment",

    not_flood_risk_prediction:
      "Not a flood-risk prediction",

    field_intersects_repaired_basin_geometry:
      "Field intersects a screened, repaired basin geometry",

    approved_compatible_datasets_unavailable:
      "Approved compatible datasets unavailable",

    basin_hierarchy_not_fully_verified:
      "Basin hierarchy is not fully verified",
  };

  return labels[flag] ?? flag.replace(/_/g, " ");
}

export function formatHydrologyDate(
  value: string | null,
): string {
  if (!value) {
    return "Unavailable";
  }

  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return "Unavailable";
  }

  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(date) + " UTC";
}
