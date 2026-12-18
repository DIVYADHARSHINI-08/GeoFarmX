import type {
  AgricultureAcquisition,
  AgricultureObservation,
  AgricultureProvenance,
  AgricultureTarget,
} from "../../api/agriculture";

export function suitabilityValue(
  observation: AgricultureObservation,
): number | null {
  const value = observation.suitability_index;

  return observation.publishable === true &&
    typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= 100
    ? value
    : null;
}

export function coveragePercent(
  fraction: unknown,
): number | null {
  return typeof fraction === "number" &&
    Number.isFinite(fraction) &&
    fraction >= 0 &&
    fraction <= 1
    ? fraction * 100
    : null;
}

export function formatAgriculture(
  value: unknown,
  digits = 2,
): string {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(digits)
    : "Unavailable";
}

export function acquisitionMatches(
  item: AgricultureAcquisition,
  target: AgricultureTarget,
): boolean {
  return item.field_boundary_id === target.boundaryId &&
    item.source_code === "fao_gaez_v5";
}

export function observationMatches(
  observation: AgricultureObservation,
  acquisition: AgricultureAcquisition,
): boolean {
  return observation.acquisition_id === acquisition.id &&
    observation.field_boundary_id === acquisition.field_boundary_id &&
    observation.crop_code === acquisition.crop_code &&
    observation.reference_period === acquisition.reference_period &&
    observation.management === acquisition.management &&
    observation.climate_model === acquisition.climate_model;
}

export function provenanceMatches(
  provenance: AgricultureProvenance,
  acquisition: AgricultureAcquisition,
): boolean {
  return provenance.acquisition_id === acquisition.id &&
    provenance.field_boundary_id === acquisition.field_boundary_id &&
    provenance.source_code === acquisition.source_code &&
    provenance.crop_code === acquisition.crop_code &&
    provenance.reference_period === acquisition.reference_period &&
    provenance.management === acquisition.management &&
    provenance.climate_model === acquisition.climate_model &&
    provenance.payload_sha256 === acquisition.payload_sha256;
}

export function managementLabel(value: string): string {
  return value === "rainfed_low_input"
    ? "Rainfed, low input"
    : value.replaceAll("_", " ");
}
