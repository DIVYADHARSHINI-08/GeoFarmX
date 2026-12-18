import type { ProfileDetail, ProfileTarget, SectionStatus } from "../../api/profile";

export function profileStatusLabel(status: SectionStatus): string {
  return ({
    available: "Available at cutoff", partial: "Partial",
    no_data: "No data", stale: "Stale at cutoff",
    not_configured: "Not configured", not_evaluated: "Not evaluated",
  })[status] ?? "Unknown";
}
export function valueText(value: unknown, digits = 2): string {
  if (typeof value === "number" && Number.isFinite(value)) {
    return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(value);
  }
  return typeof value === "string" && value.trim() ? value : "Unavailable";
}
export function dateText(value: unknown): string {
  if (typeof value !== "string") return "Unavailable";
  const time = new Date(value);
  return Number.isFinite(time.getTime()) ? time.toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) + " IST" : "Unavailable";
}
export function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
}
export function records(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.map(record) : [];
}
export function matchesProfileTarget(p: ProfileDetail, t: ProfileTarget): boolean {
  return p.field_boundary_id === t.boundaryId &&
    p.identity.field_boundary_id === t.boundaryId &&
    p.identity.boundary_version === t.boundaryVersion &&
    p.identity.field_id === t.fieldId && p.identity.farm_id === t.farmId &&
    p.snapshot_only === true;
}
export function evidencePercentage(usable: number, total: number): number | null {
  return Number.isSafeInteger(usable) && Number.isSafeInteger(total) &&
    total > 0 && usable >= 0 && usable <= total ? usable / total * 100 : null;
}
