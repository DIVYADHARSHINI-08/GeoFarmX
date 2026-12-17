import type {
  AdministrativeStatus,
} from "../../api/location";


export function formatCoordinate(
  value: number | null | undefined,
): string {
  if (
    typeof value !== "number" ||
    !Number.isFinite(value)
  ) {
    return "—";
  }

  return `${value.toFixed(6)}°`;
}


export function formatSpatialNumber(
  value: number | string | null | undefined,
  digits = 2,
): string {
  if (
    value === null ||
    value === undefined ||
    (typeof value === "string" &&
      value.trim() === "")
  ) {
    return "—";
  }

  const numericValue = Number(value);

  if (!Number.isFinite(numericValue)) {
    return "—";
  }

  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(numericValue);
}


export function areaToHectares(
  areaM2: number | string,
): number | null {
  if (
    typeof areaM2 === "string" &&
    areaM2.trim() === ""
  ) {
    return null;
  }

  const value = Number(areaM2);

  if (!Number.isFinite(value) || value < 0) {
    return null;
  }

  return value / 10000;
}


export function displayOptionalText(
  value: unknown,
): string {
  return typeof value === "string" &&
    value.trim().length > 0
    ? value.trim()
    : "Not available";
}


export function describeAdministrativeStatus(
  status: AdministrativeStatus,
): {
  label: string;
  description: string;
  tone: "success" | "warning" | "neutral";
} {
  switch (status) {
    case "resolved":
      return {
        label: "Resolved",
        description:
          "Administrative context was resolved using the configured dataset.",
        tone: "success",
      };

    case "unresolved":
      return {
        label: "Unresolved",
        description:
          "No suitable administrative region was identified for the complete field boundary.",
        tone: "warning",
      };

    case "ambiguous":
      return {
        label: "Ambiguous",
        description:
          "The field has multiple administrative candidates or an uncertain administrative assignment.",
        tone: "warning",
      };

    case "not_configured":
    default:
      return {
        label: "Not configured",
        description:
          "An administrative boundary dataset has not yet been configured.",
        tone: "neutral",
      };
  }
}