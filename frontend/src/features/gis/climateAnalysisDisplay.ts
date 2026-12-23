import { climateMetrics } from "../../api/climateAnalysis";
import type { ClimateRun, ClimateGeneration, ClimateDetail, ClimateMetric, ClimatePeriod, ClimatePage, ClimateEvidence, ClimateFlags, SeasonSummary, MetricCode } from "../../api/climateAnalysis";
import type { ProfileTarget } from "../../api/profile";
import type { SelectedProfile } from "./decisionDisplay";

export const metricCodes = Object.keys(climateMetrics) as MetricCode[];
export const climateStatusLabels = { complete: "Complete", partial: "Partial", insufficient_data: "Insufficient data", no_data: "No data", incomplete: "Incomplete" };
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const count = (v: unknown): v is number => finite(v) && Number.isSafeInteger(v) && v >= 0;
const text = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const instant = (v: unknown): v is string => text(v) && Number.isFinite(Date.parse(v));
const digest = (v: unknown) => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
const ids = (v: unknown): v is string[] => Array.isArray(v) && v.every(text) && new Set(v).size === v.length;
const isoDate = (v: unknown): v is string => text(v) && /^\d{4}-\d{2}-\d{2}$/.test(v) && instant(v) && new Date(v).toISOString().slice(0,10) === v;
const equalIds = (a: string[], b: string[]) => { const set = new Set(b); return a.length === b.length && a.every(x => set.has(x)); };
const flags = (v: ClimateFlags) => v.prediction_performed === false && v.recommendation_generated === false && v.external_acquisition_performed === false && v.climate_normal_assessed === false && v.trend_assessed === false;
export const climateNumber = (v: number | null) => finite(v) ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(v) : "Unavailable";
export const unitLabel = (u: string) => u === "degC" ? "°C" : u === "MJ/m2" ? "MJ/m²" : u;
export const cutoffYear = (cutoff: string) => instant(cutoff) ? Math.min(9998, Number(cutoff.slice(0,4))) : 0;
export const validClimateYear = (v: unknown, cutoff: string) => count(v) && v >= 1950 && v <= cutoffYear(cutoff);
function summary(s: SeasonSummary) {
  return count(s.complete_periods) && count(s.partial_periods) && count(s.no_data_periods)
    && s.complete_periods + s.partial_periods + s.no_data_periods === 5;
}
export function matchesClimateRun(r: ClimateRun, t: ProfileTarget, p: SelectedProfile) {
  try {
    return text(r.id) && text(r.result_id) && r.profile_id === p.id && r.profile_version === p.version
      && r.field_boundary_id === t.boundaryId && r.boundary_version === t.boundaryVersion
      && instant(r.profile_cutoff) && Date.parse(r.profile_cutoff) === Date.parse(p.as_of)
      && validClimateYear(r.assessment_year,p.as_of) && r.execution_status === "succeeded"
      && r.method_version === "climate_reference_analysis_v2"
      && ["complete","partial","insufficient_data"].includes(r.analysis_status)
      && ["available","insufficient_data"].includes(r.result_status)
      && instant(r.started_at) && instant(r.finished_at) && Date.parse(r.finished_at) >= Date.parse(r.started_at)
      && count(r.evidence_count) && digest(r.report_sha256) && summary(r.seasonal_summary) && flags(r);
  } catch { return false; }
}
function pageOK<T>(p: ClimatePage<T>, offset: number, limit: number) {
  return count(offset) && count(p.total) && p.offset === offset && p.limit === limit
    && Array.isArray(p.items) && p.items.length === Math.max(0,Math.min(limit,p.total-offset));
}
export function matchesClimateHistory(p: ClimatePage<ClimateRun>, t: ProfileTarget, profile: SelectedProfile, offset: number) {
  try { return pageOK(p,offset,20) && ids(p.items.map(x=>x.id)) && p.items.every(x=>matchesClimateRun(x,t,profile)); } catch { return false; }
}
export function matchesClimateGeneration(r: ClimateGeneration, t: ProfileTarget, p: SelectedProfile, year: number) {
  return matchesClimateRun(r,t,p) && r.assessment_year === year && r.previous_runs_preserved === true;
}
export function validMetric(m: ClimateMetric, code: MetricCode, period: ClimatePeriod) {
  return m.unit === climateMetrics[code][1] && m.expected_days === period.expected_days
    && m.batch_calendar_days === period.batch_calendar_days && count(m.valid_days)
    && m.valid_days <= m.batch_calendar_days && m.missing_days === m.expected_days-m.valid_days
    && m.coverage_fraction === m.valid_days/m.expected_days && ids(m.observation_ids)
    && m.observation_ids.length === m.valid_days && text(m.model) && text(m.source_variable) && text(m.aggregation_method)
    && (m.valid_days === m.expected_days ? m.status === "complete" && finite(m.value)
      : m.value === null && m.status === (m.valid_days === 0 ? "no_data" : "incomplete"))
    && (m.value === null || code.includes("temperature") || m.value >= 0)
    && (code !== "rainy_days" || m.value === null || count(m.value) && m.value <= m.expected_days);
}
export function validPeriod(p: ClimatePeriod) {
  if (!isoDate(p.start_date) || !isoDate(p.end_date) || !count(p.expected_days)
    || p.expected_days < 1 || p.expected_days !== (Date.parse(p.end_date)-Date.parse(p.start_date))/86400000+1
    || !count(p.batch_calendar_days) || p.batch_calendar_days > p.expected_days
    || p.batch_calendar_coverage_fraction !== p.batch_calendar_days/p.expected_days
    || Object.keys(p.metrics).length !== metricCodes.length || !metricCodes.every(c=>validMetric(p.metrics[c],c,p))) return false;
  const statuses = metricCodes.map(c=>p.metrics[c].status);
  return p.status === (statuses.every(s=>s==="complete") ? "complete" : statuses.every(s=>s==="no_data") ? "no_data" : "partial");
}
const union = (periods: ClimatePeriod[]) => [...new Set(periods.flatMap(p=>metricCodes.flatMap(c=>p.metrics[c].observation_ids)))];
export function matchesClimateDetail(d: ClimateDetail, selected: ClimateRun, t: ProfileTarget, p: SelectedProfile) {
  try {
    const r = d.report, y = d.assessment_year;
    if (!matchesClimateRun(d,t,p) || d.id !== selected.id || d.report_sha256 !== selected.report_sha256
      || d.result_id !== selected.result_id || d.assessment_year !== selected.assessment_year
      || d.evidence_count !== selected.evidence_count || d.analysis_status !== selected.analysis_status
      || d.result_status !== selected.result_status || !flags(r) || r.profile_id !== p.id || r.profile_version !== p.version
      || r.field_boundary_id !== t.boundaryId || r.boundary_version !== t.boundaryVersion
      || Date.parse(r.profile_cutoff)!==Date.parse(p.as_of) || r.assessment_year !== y
      || r.analysis_version !== d.method_version || r.analysis_status !== d.analysis_status
      || r.analysis_status_scope !== "calendar_year" || !finite(r.rainy_day_threshold_mm)
      || r.rainy_day_threshold_mm < 0 || !Array.isArray(r.limitations) || !r.limitations.every(text)
      || !r.source_provenance || !Array.isArray(r.source_provenance.sources)
      || !Array.isArray(r.monthly) || r.monthly.length !== 12 || !Array.isArray(r.seasonal) || r.seasonal.length !== 5) return false;
    const periods = [r.annual,...r.monthly,...r.seasonal];
    if (!periods.every(validPeriod) || r.annual.period_type !== "annual" || r.annual.label !== String(y)
      || r.annual.start_date !== `${y}-01-01` || r.annual.end_date !== `${y}-12-31`
      || !r.monthly.every((m,i)=>m.period_type==="monthly" && m.label===`${y}-${String(i+1).padStart(2,"0")}`)
      || !r.seasonal.every((m,i)=>m.period_type==="seasonal" && m.label===[`${y}-DJF`,`${y}-MAM`,`${y}-JJA`,`${y}-SON`,`${y+1}-DJF`][i])) return false;
    const a = union([r.annual]), s = union(r.seasonal), all = union(periods);
    return ids(r.observation_ids) && ids(r.annual_observation_ids) && equalIds(a,r.annual_observation_ids)
      && equalIds(a,union(r.monthly)) && equalIds(all,r.observation_ids) && r.observation_count === all.length
      && r.annual_observation_count === a.length && r.seasonal_observation_count === s.length
      && d.evidence_count === all.length && r.analysis_status === (r.annual.status==="complete"?"complete":a.length?"partial":"insufficient_data")
      && d.result_status === (periods.some(x=>metricCodes.some(c=>x.metrics[c].status==="complete"))?"available":"insufficient_data")
      && summary(r.seasonal_summary) && (["complete","partial","no_data"] as const).every(k=>
        r.seasonal_summary[`${k}_periods`] === r.seasonal.filter(x=>x.status===k).length
        && d.seasonal_summary[`${k}_periods`] === r.seasonal_summary[`${k}_periods`]
        && selected.seasonal_summary[`${k}_periods`] === r.seasonal_summary[`${k}_periods`]);
  } catch { return false; }
}
export function matchesClimateEvidence(page: ClimatePage<ClimateEvidence>, detail: ClimateDetail, offset: number) {
  try {
    const linked = new Set(detail.report.observation_ids);
    return pageOK(page,offset,25) && page.total === detail.evidence_count && ids(page.items.map(x=>x.observation_id))
      && page.items.every(x=>linked.has(x.observation_id) && x.evidence_type==="reanalysis"
        && finite(x.value) && isoDate(x.local_date) && text(x.acquisition_id) && text(x.source_code)
        && text(x.model) && text(x.variable_code) && text(x.unit) && text(x.quality_status)
        && ["supporting","limiting"].includes(x.evidence_role) && text(x.explanation)
        && instant(x.valid_from) && instant(x.valid_to) && Date.parse(x.valid_from)<=Date.parse(x.valid_to)
        && detail.report.source_provenance.sources.some(s=>s.acquisition_id===x.acquisition_id && s.source_code===x.source_code && s.model===x.model));
  } catch { return false; }
}
