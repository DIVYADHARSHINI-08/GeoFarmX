import { useEffect, useId, useRef, useState } from "react";
import {
  cropCatalogue, generateCropAnalysis, getCropEvidence, getCropHistory, getCropReport,
} from "../../api/cropAnalysis";
import type {
  CropCode, CropDetail, CropEvidence, CropPage, CropRun, ReferenceRange, WithheldConstraint,
} from "../../api/cropAnalysis";
import type { ProfileTarget } from "../../api/profile";
import type { SelectedProfile } from "./decisionDisplay";
import {
  cropNumber, cropReferenceUrl, cropStatusLabels, cutoffYear, isCropCode,
  matchesCropDetail, matchesCropEvidence, matchesCropGeneration, matchesCropHistory,
  validAssessmentYear,
} from "./cropAnalysisDisplay";
import { dateText } from "./profileDisplay";
import "../../styles/geo-decision.css";
import "../../styles/crop-analysis.css";

function Range({ reference, unit }: { reference: ReferenceRange; unit: string }) {
  return (
    <dl className="gf-crop-ranges">
      <div>
        <dt>Published optimal range</dt>
        <dd>{cropNumber(reference.optimal_min)} – {cropNumber(reference.optimal_max)} {unit}</dd>
      </div>
      <div>
        <dt>Published absolute range</dt>
        <dd>{cropNumber(reference.absolute_min)} – {cropNumber(reference.absolute_max)} {unit}</dd>
      </div>
    </dl>
  );
}

function WithheldCard({ title, constraint }: { title: string; constraint: WithheldConstraint }) {
  return (
    <article className="gf-crop-card">
      <div className="gf-profile-section-top">
        <h4>{title}</h4>
        <span className="gf-decision-badge gf-decision-insufficient_data">
          {cropStatusLabels[constraint.status]}
        </span>
      </div>
      <Range reference={constraint.reference} unit={constraint.unit === "degC" ? "°C" : "pH"} />
      <p>Evaluated value: unavailable</p>
      <p className="gf-profile-muted">{constraint.available_observation_count} usable observations before compatibility screening</p>
      <p>{constraint.limitation}</p>
    </article>
  );
}

function EvidenceExplorer({ target, detail }: { target: ProfileTarget; detail: CropDetail }) {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<CropPage<CropEvidence> | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getCropEvidence(target, detail.id, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesCropEvidence(data, detail, offset)) throw new Error("Evidence mismatch");
        setPage(data);
        setError("");
      } catch {
        if (!controller.signal.aborted) setError("Crop evidence could not be verified.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, detail, offset, revision]);

  function move(next: number) {
    setPage(null);
    setError("");
    setOffset(next);
  }

  return (
    <section className="gf-profile-evidence gf-crop-evidence">
      <h4>Scientific observation evidence</h4>
      {error ? (
        <>
          <p role="alert" className="gf-profile-notice">{error}</p>
          <button type="button" onClick={() => { setError(""); setPage(null); setRevision(v => v + 1); }}>
            Retry evidence
          </button>
        </>
      ) : !page ? <p role="status">Loading crop evidence...</p> : (
        <>
          <p className="gf-profile-muted">{page.total} observation evidence relationships</p>
          {!page.items.length ? <p>No observation evidence linked to this report.</p> : (
            <div className="gf-profile-table-wrap">
              <table>
                <thead><tr><th>Source and variable</th><th>Value</th><th>Role</th><th>Quality</th><th>Period and provenance</th></tr></thead>
                <tbody>
                  {page.items.map(item => (
                    <tr key={item.observation_id}>
                      <td><strong>{item.variable_code}</strong><small>{item.source_code}</small><small>{item.evidence_type}</small></td>
                      <td>{cropNumber(item.value)} {item.unit}</td>
                      <td>{item.evidence_role}</td><td>{item.quality_status}</td>
                      <td>
                        <small>{dateText(item.valid_from)} – {dateText(item.valid_to)}</small>
                        <p>{item.explanation}</p>
                        <details><summary>Observation and acquisition IDs</summary>
                          <small><code>{item.observation_id}</code></small>
                          <small><code>{item.acquisition_id}</code></small>
                        </details>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="gf-profile-actions">
            <button type="button" disabled={offset === 0} onClick={() => move(Math.max(0, offset - page.limit))}>Previous page</button>
            <span>{page.total && page.items.length ? offset + 1 : 0} - {offset + page.items.length} of {page.total}</span>
            <button type="button" disabled={offset + page.items.length >= page.total} onClick={() => move(offset + page.limit)}>Next page</button>
          </div>
        </>
      )}
    </section>
  );
}

function SavedCropReport({ target, profile, selection }: {
  target: ProfileTarget; profile: SelectedProfile; selection: CropRun;
}) {
  const [detail, setDetail] = useState<CropDetail | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [evidenceOpen, setEvidenceOpen] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getCropReport(target, selection.id, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesCropDetail(data, selection, target, profile)) throw new Error("Report mismatch");
        setDetail(data);
        setError("");
      } catch {
        if (!controller.signal.aborted) setError("The stored crop report could not be verified.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, profile, selection, revision]);

  if (error) return (
    <>
      <p role="alert" className="gf-profile-notice">{error}</p>
      <button type="button" onClick={() => { setError(""); setDetail(null); setEvidenceOpen(false); setRevision(v => v + 1); }}>Retry report</button>
    </>
  );
  if (!detail) return <p role="status">Loading saved crop analysis...</p>;

  const report = detail.report;
  const rainfall = report.constraints.annual_rainfall;
  const annual = rainfall.annual_evidence;
  return (
    <>
      <div className="gf-profile-result gf-crop-report-heading">
        <div>
          <h4>{report.common_name} · {report.assessment_year}</h4>
          <p className="gf-profile-muted"><i>{report.scientific_name}</i> · GAEZ {report.gaez_crop_code}</p>
          <p className="gf-profile-muted">Executed: {dateText(detail.finished_at)} | Evidence cutoff: {dateText(detail.profile_cutoff)}</p>
        </div>
        <span className={`gf-decision-badge gf-decision-${report.analysis_status === "partial" ? "limited" : "insufficient_data"}`}>
          {cropStatusLabels[report.analysis_status]}
        </span>
      </div>
      <dl className="gf-crop-kpis">
        <div><dt>Overall suitability</dt><dd>Not assessed</dd></div>
        <div><dt>Evaluated constraints</dt><dd>{report.evaluated_constraint_count} / {report.registered_constraint_count}</dd></div>
        <div><dt>Evidence links</dt><dd>{detail.evidence_count}</dd></div>
      </dl>

      <section className="gf-crop-card">
        <h4>Historical regional suitability · FAO / IIASA GAEZ</h4>
        {report.regional_context.scenarios.length === 0 ? (
          <p>No eligible regional scenario for this crop in the saved profile.</p>
        ) : (
          <div className="gf-crop-scenarios">
            {report.regional_context.scenarios.map(s => (
              <article className="gf-crop-scenario" key={s.observation_id}>
                <div className="gf-profile-section-top">
                  <span>{s.reference_period} · {s.management.replaceAll("_", " ")}</span>
                  <span className="gf-decision-badge">{s.quality_status}</span>
                </div>
                <div className="gf-crop-index"><strong>{cropNumber(s.suitability_index)} / 100</strong><span>Regional model index</span></div>
                <progress max={100} value={s.suitability_index} aria-label="Historical regional suitability index" />
                <p className="gf-profile-muted">Valid field coverage: {cropNumber(s.valid_area_fraction * 100)}% · GAEZ v{s.dataset_version}</p>
                <p className="gf-profile-muted">Climate model: {s.climate_model ?? "Unavailable"} | Scenario: {s.scenario ?? "Unavailable"}</p>
                <details>
                  <summary>Regional source provenance</summary>
                  <p>Source generation pinned. Full original source checksum not verified.</p>
                  <p>{s.attribution ?? "Attribution unavailable"}</p>
                  <p>License: {s.license_identifier ?? "Unavailable"}</p>
                  <dl className="gf-profile-metrics">
                    <div><dt>Observation</dt><dd><code>{s.observation_id}</code></dd></div>
                    <div><dt>Acquisition</dt><dd><code>{s.acquisition_id}</code></dd></div>
                    <div><dt>Payload SHA256</dt><dd><code>{s.payload_sha256}</code></dd></div>
                  </dl>
                </details>
              </article>
            ))}
          </div>
        )}
        <p className="gf-profile-muted">{report.regional_context.limitation}</p>
      </section>

      <section className="gf-crop-card">
        <div className="gf-profile-section-top">
          <h4>Annual rainfall reference screening</h4>
          <span className="gf-decision-badge">{cropStatusLabels[rainfall.status]}</span>
        </div>
        <div className="gf-crop-kpis">
          <div><span>Historical annual total</span><strong>{annual.annual_rainfall_mm === null ? "Unavailable" : `${cropNumber(annual.annual_rainfall_mm)} mm`}</strong></div>
          <div><span>Valid daily observations</span><strong>{annual.valid_days} / {annual.expected_days}</strong></div>
          <div><span>Daily coverage</span><strong>{cropNumber(annual.coverage_fraction * 100)}%</strong></div>
        </div>
        <progress max={1} value={annual.coverage_fraction} aria-label="Annual rainfall daily evidence coverage" />
        <p className="gf-profile-muted">{annual.missing_days} missing days · Calendar year {annual.year}</p>
        {annual.annual_rainfall_mm === null && <p className="gf-crop-withheld">Annual total withheld because the saved evidence does not cover the complete calendar year.</p>}
        <Range reference={rainfall.reference} unit="mm/year" />
        <p className="gf-profile-muted">
          Source: {rainfall.evidence_provenance.source_code ?? "Unavailable"} · Timezone: {rainfall.evidence_provenance.timezone ?? "Unavailable"}
        </p>
        <details>
          <summary>Rainfall interpretation and limitations</summary>
          <ul className="gf-profile-limitations">{rainfall.limitations.map((note, i) => <li key={i}>{note}</li>)}</ul>
          {rainfall.evidence_provenance.acquisition_id && <p>Acquisition: <code>{rainfall.evidence_provenance.acquisition_id}</code></p>}
        </details>
      </section>

      <div className="gf-crop-constraints">
        <WithheldCard title="Temperature reference" constraint={report.constraints.temperature} />
        <WithheldCard title="Soil pH reference" constraint={report.constraints.soil_ph} />
      </div>
      <p className="gf-profile-muted">Scientific references: <a href={cropReferenceUrl(report.crop_code)} target="_blank" rel="noopener noreferrer">FAO EcoCrop species data sheet</a>. Published ranges are not locally calibrated cultivar-specific limits.</p>

      <details>
        <summary>Scientific limitations and report provenance</summary>
        <ul className="gf-profile-limitations">{report.limitations.map((note, i) => <li key={i}>{note}</li>)}</ul>
        <dl className="gf-profile-metrics">
          <div><dt>Analysis method</dt><dd>{detail.method_version}</dd></div>
          <div><dt>Reference registry</dt><dd>{report.requirements_version}</dd></div>
          <div><dt>Profile</dt><dd><code>{detail.profile_id}</code></dd></div>
          <div><dt>Run</dt><dd><code>{detail.id}</code></dd></div>
          <div><dt>Result</dt><dd><code>{detail.result_id}</code></dd></div>
          <div><dt>Stored report SHA256</dt><dd><code>{detail.report_sha256}</code></dd></div>
        </dl>
        <p className="gf-profile-muted">Report and linked evidence verified by the server. No predictions, crop rankings or recommendations generated.</p>
      </details>
      <button type="button" aria-expanded={evidenceOpen} onClick={() => setEvidenceOpen(v => !v)}>
        {evidenceOpen ? "Hide crop evidence" : "Inspect crop evidence"}
      </button>
      {evidenceOpen && <EvidenceExplorer target={target} detail={detail} />}
    </>
  );
}

export function CropAnalysisPanel({ target, profile }: { target: ProfileTarget; profile: SelectedProfile }) {
  const headingId = useId();
  const maxYear = cutoffYear(profile.as_of);
  const [crop, setCrop] = useState<CropCode>("csv");
  const [year, setYear] = useState(String(Math.max(1, maxYear - 1)));
  const [history, setHistory] = useState<CropPage<CropRun> | null>(null);
  const [selected, setSelected] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const alive = useRef(true);
  const generationLock = useRef(false);
  const preferredRun = useRef("");

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getCropHistory(target, profile.id, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesCropHistory(data, target, profile, offset)) throw new Error("History mismatch");
        setHistory(data);
        setSelected(data.items.some(x => x.id === preferredRun.current)
          ? preferredRun.current : data.items[0]?.id ?? "");
        preferredRun.current = "";
        setError("");
        setNeedsRefresh(false);
      } catch {
        if (!controller.signal.aborted) setError("Crop analysis history could not be verified. Refresh to retry.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, profile, offset, revision]);

  function refresh() {
    setHistory(null);
    setSelected("");
    setConfirmed(false);
    setError("");
    setOffset(0);
    setRevision(v => v + 1);
  }

  function move(next: number) {
    setHistory(null);
    setSelected("");
    setConfirmed(false);
    setError("");
    setOffset(next);
  }

  const validYear = /^\d{1,4}$/.test(year) && validAssessmentYear(Number(year), profile.as_of);

  async function generate() {
    if (!confirmed || !validYear || !history || needsRefresh || generationLock.current) return;
    generationLock.current = true;
    setBusy(true);
    setConfirmed(false);
    setNotice("");
    try {
      const result = await generateCropAnalysis(target, profile.id, crop, Number(year));
      if (!alive.current) return;
      if (!matchesCropGeneration(result, target, profile, crop, Number(year))) throw new Error("Generation response mismatch");
      preferredRun.current = result.id;
      setNotice("New crop reference report saved. Previous reports are preserved.");
      refresh();
    } catch {
      if (alive.current) {
        setNeedsRefresh(true);
        setNotice("Generation could not be confirmed. A report may already exist. Refresh history and verify the outcome before submitting again.");
      }
    } finally {
      generationLock.current = false;
      if (alive.current) setBusy(false);
    }
  }

  const selection = history?.items.find(x => x.id === selected);
  return (
    <section className="gf-decision-panel gf-crop-panel" aria-labelledby={headingId}>
      <header className="gf-profile-header">
        <div>
          <h3 id={headingId}>Crop Analytical Intelligence</h3>
          <p className="gf-profile-muted">Saved profile version {profile.version} | Boundary version {target.boundaryVersion}</p>
        </div>
        <button type="button" disabled={busy} onClick={refresh}>Refresh crop reports</button>
      </header>
      <p className="gf-decision-warning">Historical regional model evidence and individual scientific reference comparisons. Not an overall crop suitability assessment, yield prediction or crop recommendation.</p>
      {error && <p role="alert" className="gf-profile-notice">{error}</p>}
      {notice && <p role="status" className="gf-profile-notice">{notice}</p>}
      {!history && !error && <p role="status">Loading crop report history...</p>}
      {history && (
        <>
          <section className="gf-crop-card">
            <h4>Generate a crop reference report</h4>
            <div className="gf-crop-form">
              <label>Crop
                <select value={crop} disabled={busy} onChange={e => {
                  if (isCropCode(e.target.value)) { setCrop(e.target.value); setConfirmed(false); }
                }}>
                  {Object.entries(cropCatalogue).map(([code, entry]) => (
                    <option key={code} value={code}>{entry.name} ({entry.scientific})</option>
                  ))}
                </select>
              </label>
              <label>Assessment year
                <input type="number" min={1} max={maxYear} step={1} value={year} disabled={busy}
                  aria-invalid={!validYear} onChange={e => { setYear(e.target.value); setConfirmed(false); }} />
              </label>
            </div>
            {!validYear && <p role="alert">Enter a calendar year between 1 and {maxYear}.</p>}
            <label className="gf-profile-check">
              <input type="checkbox" checked={confirmed} disabled={busy || needsRefresh || !validYear}
                onChange={e => setConfirmed(e.target.checked)} />
              Create a new saved report using this profile's stored evidence
            </label>
            <div className="gf-crop-generate">
              <button type="button" className="gf-profile-primary"
                disabled={!confirmed || !validYear || busy || needsRefresh} onClick={() => void generate()}>
                {busy ? "Generating crop report..." : "Generate crop report"}
              </button>
              <p className="gf-profile-muted">No new external provider data is fetched. A partial calendar year may have insufficient rainfall evidence.</p>
            </div>
          </section>
          <section className="gf-crop-card gf-crop-history">
            <h4>Saved crop reports</h4>
            {history.items.length ? (
              <label>Select report
                <select value={selected} disabled={busy} onChange={e => setSelected(e.target.value)}>
                  {history.items.map(item => (
                    <option key={item.id} value={item.id}>
                      {item.common_name} | {item.assessment_year} | {cropStatusLabels[item.analysis_status]} | {dateText(item.finished_at)}
                    </option>
                  ))}
                </select>
              </label>
            ) : <p>No crop report on this page for the saved profile.</p>}
            <div className="gf-profile-actions">
              <button type="button" disabled={busy || offset === 0} onClick={() => move(Math.max(0, offset - history.limit))}>Newer reports</button>
              <span>{history.total} saved reports</span>
              <button type="button" disabled={busy || offset + history.items.length >= history.total} onClick={() => move(offset + history.limit)}>Older reports</button>
            </div>
          </section>
        </>
      )}
      {selection && <SavedCropReport key={selection.id} target={target} profile={profile} selection={selection} />}
    </section>
  );
}
