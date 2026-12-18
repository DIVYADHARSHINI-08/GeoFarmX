import { record } from "./profileDisplay";

export type GaezProfileSnapshot =
  | { kind: "legacy" }
  | { kind: "invalid" }
  | {
      kind: "valid";
      linked: number;
      selected: number;
      superseded: number;
      referenceOnly: number;
      scenarios: Record<string, unknown>[];
    };

function validCount(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isSafeInteger(value) &&
    value >= 0
  );
}

export function profileSuitability(value: unknown): number | null {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= 100
  ) ? value : null;
}

export function profileCoverage(value: unknown): number | null {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= 1
  ) ? value * 100 : null;
}

function nonempty(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

export function parseGaezProfile(
  data: Record<string, unknown>,
): GaezProfileSnapshot {
  if (!Object.prototype.hasOwnProperty.call(data, "gaez_suitability")) {
    return { kind: "legacy" };
  }

  const snapshot = record(data.gaez_suitability);

  const linked = snapshot.linked_observation_count;
  const selected = snapshot.selected_scenario_count;
  const superseded = snapshot.superseded_acquisition_count;

  const counts = record(snapshot.evidence_counts);

  const usable = counts.usable;
  const referenceOnly = counts.reference_only;
  const missing = counts.missing;
  const excluded = counts.excluded;

  if (
    snapshot.fusion_version !== "gaez_profile_fusion_v1" ||
    snapshot.decision_readiness_assessed !== false ||
    !validCount(linked) ||
    !validCount(selected) ||
    !validCount(superseded) ||
    !validCount(usable) ||
    !validCount(referenceOnly) ||
    !validCount(missing) ||
    !validCount(excluded) ||
    usable + referenceOnly + missing + excluded !== linked ||
    selected !== usable ||
    superseded > referenceOnly ||
    !Array.isArray(snapshot.scenarios) ||
    snapshot.scenarios.length !== selected
  ) {
    return { kind: "invalid" };
  }

  const seenScenarios = new Set<string>();
  const seenObservations = new Set<string>();

  const scenarios = snapshot.scenarios.map(record);

  for (const scenario of scenarios) {
    const score = profileSuitability(scenario.suitability_index);
    const coverage = profileCoverage(scenario.valid_area_fraction);

    const nativeCells = scenario.native_cell_count;
    const validCells = scenario.valid_cell_count;

    const observationId = scenario.observation_id;

    if (
      scenario.source_code !== "fao_gaez_v5" ||
      scenario.dataset_version !== "5" ||
      scenario.scenario !== "historical" ||
      !nonempty(scenario.crop_code) ||
      !nonempty(scenario.reference_period) ||
      !nonempty(scenario.management) ||
      !nonempty(scenario.climate_model) ||
      !nonempty(observationId) ||
      !nonempty(scenario.acquisition_id) ||
      !nonempty(scenario.payload_sha256) ||
      score === null ||
      coverage === null ||
      coverage < 80 ||
      !validCount(nativeCells) ||
      !validCount(validCells) ||
      validCells === 0 ||
      validCells > nativeCells ||
      !validCount(scenario.eligible_acquisition_count) ||
      scenario.eligible_acquisition_count === 0 ||
      scenario.source_generation_pinned !== true ||
      scenario.decision_readiness_assessed !== false ||
      (
        scenario.quality_status !== "warning" &&
        scenario.quality_status !== "good"
      )
    ) {
      return { kind: "invalid" };
    }

    const key = JSON.stringify([
      scenario.dataset_version,
      scenario.crop_code,
      scenario.reference_period,
      scenario.management,
      scenario.climate_model,
      scenario.scenario,
    ]);

    if (
      seenScenarios.has(key) ||
      seenObservations.has(observationId)
    ) {
      return { kind: "invalid" };
    }

    seenScenarios.add(key);
    seenObservations.add(observationId);
  }

  return {
    kind: "valid",
    linked,
    selected,
    superseded,
    referenceOnly,
    scenarios,
  };
}
