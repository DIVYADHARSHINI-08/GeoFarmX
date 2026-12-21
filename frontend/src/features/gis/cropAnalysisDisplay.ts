import { cropCatalogue } from "../../api/cropAnalysis";
import type {
  CropCode, CropRun, CropDetail, CropGeneration, CropPage, CropEvidence,
  ReferenceRange, WithheldConstraint, CropReport,
} from "../../api/cropAnalysis";
import type { ProfileTarget } from "../../api/profile";
import type { SelectedProfile } from "./decisionDisplay";

export const cropStatusLabels = {
  partial: "Partial",
  insufficient_data: "Insufficient data",
  not_evaluated: "Not evaluated",
  within_optimal_range: "Within optimal reference range",
  within_absolute_range: "Within absolute reference range",
  outside_published_range: "Outside published reference range",
} as const;

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const count = (v: unknown): v is number => finite(v) && Number.isSafeInteger(v) && v >= 0;
const text = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const optionalText = (v: unknown) => v === null || typeof v === "string";
const digest = (v: unknown) => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(text);
const instant = (v: unknown) => text(v) && Number.isFinite(Date.parse(v));
const sameInstant = (a: string, b: string) => instant(a) && instant(b) && Date.parse(a) === Date.parse(b);

export function isCropCode(v: unknown): v is CropCode {
  return typeof v === "string" && Object.prototype.hasOwnProperty.call(cropCatalogue, v);
}

export function cutoffYear(cutoff: string) {
  const year = Number(cutoff.slice(0, 4));
  return instant(cutoff) && Number.isInteger(year) && year >= 1
    ? Math.min(year, 9998) : 0;
}

export function validAssessmentYear(value: unknown, cutoff: string) {
  return count(value) && value >= 1 && value <= cutoffYear(cutoff);
}

export function cropReferenceUrl(code: CropCode) {
  return `https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=${cropCatalogue[code].id}`;
}

export function validReference(ref: ReferenceRange) {
  return ref != null && [ref.absolute_min, ref.optimal_min, ref.optimal_max, ref.absolute_max].every(finite)
    && ref.absolute_min <= ref.optimal_min && ref.optimal_min <= ref.optimal_max
    && ref.optimal_max <= ref.absolute_max;
}

export function matchesCropRun(run: CropRun, target: ProfileTarget, profile: SelectedProfile): boolean {
  try {
    return (
      text(run.id) && text(run.result_id) && run.profile_id === profile.id
      && run.profile_version === profile.version && run.field_boundary_id === target.boundaryId
      && sameInstant(run.profile_cutoff, profile.as_of)
      && isCropCode(run.crop_code)
      && run.common_name === cropCatalogue[run.crop_code].name
      && run.gaez_crop_code === cropCatalogue[run.crop_code].gaez
      && validAssessmentYear(run.assessment_year, profile.as_of)
      && run.method_version === "crop_analysis_v1" && run.execution_status === "succeeded"
      && ["partial", "insufficient_data"].includes(run.analysis_status)
      && instant(run.started_at) && instant(run.finished_at)
      && Date.parse(run.finished_at) >= Date.parse(run.started_at)
      && count(run.evidence_count) && digest(run.report_sha256)
      && run.overall_suitability === "not_assessed"
      && run.prediction_performed === false && run.recommendation_generated === false
    );
  } catch { return false; }
}

function validPage<T>(page: CropPage<T>, offset: number, limit: number) {
  return count(offset) && count(page.total) && page.offset === offset && page.limit === limit
    && Array.isArray(page.items) && page.items.length === Math.max(0, Math.min(limit, page.total - offset));
}

export function matchesCropHistory(page: CropPage<CropRun>, target: ProfileTarget, profile: SelectedProfile, offset: number) {
  try {
    return validPage(page, offset, 20) && new Set(page.items.map(x => x.id)).size === page.items.length
      && page.items.every(x => matchesCropRun(x, target, profile));
  } catch { return false; }
}

export function matchesCropGeneration(run: CropGeneration, target: ProfileTarget, profile: SelectedProfile, code: CropCode, year: number) {
  return matchesCropRun(run, target, profile) && run.crop_code === code && run.assessment_year === year
    && run.actual_crop_inferred === false && run.external_acquisition_performed === false
    && run.previous_runs_preserved === true;
}

function withheld(c: WithheldConstraint, variable: string, unit: string) {
  return c.variable === variable && c.unit === unit && validReference(c.reference)
    && c.evaluated_value === null && count(c.available_observation_count)
    && c.status === (c.available_observation_count > 0 ? "not_evaluated" : "insufficient_data")
    && Array.isArray(c.comparison_evidence_ids) && c.comparison_evidence_ids.length === 0
    && text(c.limitation);
}

function expectedDays(year: number) {
  return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0) ? 366 : 365;
}

function calendarStart(year: number) { return `${String(year).padStart(4, "0")}-01-01`; }

export function matchesCropDetail(detail: CropDetail, selection: CropRun, target: ProfileTarget, profile: SelectedProfile) {
  try {
    if (!matchesCropRun(detail, target, profile)
      || detail.id !== selection.id || detail.result_id !== selection.result_id
      || detail.report_sha256 !== selection.report_sha256 || detail.crop_code !== selection.crop_code
      || detail.assessment_year !== selection.assessment_year || detail.analysis_status !== selection.analysis_status
      || detail.evidence_count !== selection.evidence_count) return false;
    const r = detail.report;
    if (r.profile_id !== detail.profile_id || r.profile_version !== detail.profile_version
      || r.field_boundary_id !== detail.field_boundary_id || r.boundary_version !== target.boundaryVersion
      || !sameInstant(r.profile_cutoff, detail.profile_cutoff) || r.crop_code !== detail.crop_code
      || r.common_name !== detail.common_name || r.gaez_crop_code !== detail.gaez_crop_code
      || !text(r.crop_id) || r.scientific_name !== cropCatalogue[r.crop_code].scientific
      || r.reference_source_url !== cropReferenceUrl(r.crop_code)
      || r.assessment_year !== detail.assessment_year || r.analysis_version !== detail.method_version
      || r.requirements_version !== "ecocrop_reference_v1" || r.analysis_status !== detail.analysis_status
      || r.overall_suitability !== "not_assessed" || r.suitability_score !== null || r.rank !== null
      || r.actual_crop_inferred !== false || r.prediction_performed !== false
      || r.recommendation_generated !== false || r.external_acquisition_performed !== false
      || !strings(r.limitations) || r.registered_constraint_count !== 3) return false;

    const regional = r.regional_context;
    if (!Array.isArray(regional.scenarios) || !text(regional.limitation)
      || regional.status !== (regional.scenarios.length ? "available" : "insufficient_data")
      || !regional.scenarios.every(s =>
        s.source_code === "fao_gaez_v5" && s.crop_code === r.gaez_crop_code
        && text(s.dataset_version) && text(s.reference_period) && text(s.management)
        && optionalText(s.climate_model) && optionalText(s.scenario)
        && finite(s.suitability_index) && s.suitability_index >= 0 && s.suitability_index <= 100
        && finite(s.valid_area_fraction) && s.valid_area_fraction >= 0.8 && s.valid_area_fraction <= 1
        && ["good", "warning"].includes(s.quality_status)
        && text(s.observation_id) && text(s.acquisition_id) && digest(s.payload_sha256)
        && s.source_generation_pinned === true && s.full_source_checksum_verified === false
        && optionalText(s.attribution) && optionalText(s.license_identifier))) return false;

    const rainfall = r.constraints.annual_rainfall;
    const a = rainfall.annual_evidence;
    const p = rainfall.evidence_provenance;
    const ref = rainfall.reference;
    if (rainfall.variable !== "annual_rainfall" || rainfall.unit !== "mm/year"
      || rainfall.constraint_version !== "crop_constraints_v1" || rainfall.requirements_version !== r.requirements_version
      || rainfall.crop_code !== r.crop_code || rainfall.gaez_crop_code !== r.gaez_crop_code
      || rainfall.common_name !== r.common_name || !validReference(ref) || ref.source_url !== r.reference_source_url
      || rainfall.suitability_score !== null || rainfall.prediction_performed !== false
      || rainfall.recommendation_generated !== false || rainfall.decision_readiness_assessed !== false
      || !text(rainfall.analysis_scope) || !strings(rainfall.limitations)
      || a.year !== r.assessment_year || a.period_start !== calendarStart(a.year)
      || a.period_end_exclusive !== calendarStart(a.year + 1)
      || a.expected_days !== expectedDays(a.year) || !count(a.valid_days) || a.valid_days > a.expected_days
      || a.missing_days !== a.expected_days - a.valid_days || !finite(a.coverage_fraction)
      || Math.abs(a.coverage_fraction - a.valid_days / a.expected_days) > 1e-9
      || !strings(p.observation_ids) || p.observation_count !== a.valid_days
      || p.observation_ids.length !== a.valid_days
      || !optionalText(p.source_code) || !optionalText(p.acquisition_id) || !optionalText(p.timezone)
      || (a.valid_days > 0 && (!text(p.source_code) || !text(p.acquisition_id) || !text(p.timezone)))) return false;

    const complete = a.missing_days === 0;
    const value = a.annual_rainfall_mm;
    if (complete ? (!finite(value) || value < 0 || a.status !== "available")
      : (value !== null || a.status !== "insufficient_data")) return false;
    const expected = value === null ? "insufficient_data"
      : value >= ref.optimal_min && value <= ref.optimal_max ? "within_optimal_range"
      : value >= ref.absolute_min && value <= ref.absolute_max ? "within_absolute_range"
      : "outside_published_range";
    const ids = [...p.observation_ids, ...regional.scenarios.map(s => s.observation_id)];
    const scenarioKeys = regional.scenarios.map(s => JSON.stringify([
      s.dataset_version, s.crop_code, s.reference_period, s.management, s.climate_model, s.scenario,
    ]));
    return rainfall.status === expected
      && new Set(scenarioKeys).size === scenarioKeys.length
      && new Set(ids).size === ids.length && ids.length === detail.evidence_count
      && withheld(r.constraints.temperature, "temperature", "degC")
      && withheld(r.constraints.soil_ph, "soil_ph", "pH")
      && r.evaluated_constraint_count === (complete ? 1 : 0)
      && r.analysis_status === (complete || regional.scenarios.length ? "partial" : "insufficient_data");
  } catch { return false; }
}

export function matchesCropEvidence(page: CropPage<CropEvidence>, detail: CropDetail, offset: number) {
  try {
    const r: CropReport = detail.report;
    const rainfall = r.constraints.annual_rainfall;
    const provenance = rainfall.evidence_provenance;
    const scenarios = new Map(r.regional_context.scenarios.map(s => [s.observation_id, s]));
    const rainfallIds = new Set(provenance.observation_ids);
    return validPage(page, offset, 25) && page.total === detail.evidence_count
      && new Set(page.items.map(x => x.observation_id)).size === page.items.length
      && page.items.every(x => {
        if (!text(x.observation_id) || !text(x.acquisition_id) || !text(x.source_code)
          || !text(x.evidence_type) || !text(x.explanation) || !text(x.unit)
          || !["good", "warning"].includes(x.quality_status) || !finite(x.value)
          || !instant(x.valid_from) || !instant(x.valid_to)
          || Date.parse(x.valid_to) < Date.parse(x.valid_from)) return false;
        const scenario = scenarios.get(x.observation_id);
        if (scenario) return x.evidence_role === "contextual" && x.source_code === scenario.source_code
          && x.acquisition_id === scenario.acquisition_id && x.variable_code === "gaez_suitability_index"
          && x.value === scenario.suitability_index;
        return rainfallIds.has(x.observation_id) && x.source_code === provenance.source_code
          && x.acquisition_id === provenance.acquisition_id && x.variable_code === "rain_sum"
          && x.unit === "mm" && x.value >= 0
          && x.evidence_role === (rainfall.status === "insufficient_data" ? "limiting" : "supporting");
      });
  } catch { return false; }
}

export function cropNumber(value: number | null) {
  return finite(value) ? value.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "Unavailable";
}
