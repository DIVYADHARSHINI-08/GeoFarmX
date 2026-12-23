import { useEffect, useId, useRef, useState } from "react";
import { climateMetrics, generateClimateAnalysis, getClimateEvidence, getClimateHistory, getClimateReport } from "../../api/climateAnalysis";
import type { ClimateDetail, ClimateEvidence, ClimatePage, ClimateRun, ClimatePeriod } from "../../api/climateAnalysis";
import type { ProfileTarget } from "../../api/profile";
import type { SelectedProfile } from "./decisionDisplay";
import { climateNumber, climateStatusLabels, cutoffYear, metricCodes, unitLabel,
  matchesClimateDetail, matchesClimateEvidence, matchesClimateGeneration, matchesClimateHistory,
  validClimateYear } from "./climateAnalysisDisplay";
import { dateText } from "./profileDisplay";
import "../../styles/geo-decision.css";
import "../../styles/climate-analysis.css";

function EvidenceExplorer({ target, detail }: { target: ProfileTarget; detail: ClimateDetail }) {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ClimatePage<ClimateEvidence> | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getClimateEvidence(target, detail.id, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesClimateEvidence(data, detail, offset)) throw new Error("Evidence mismatch");
        setPage(data);
        setError("");
      } catch {
        if (!controller.signal.aborted) setError("Climate evidence could not be verified.");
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
    <section className="gf-profile-evidence gf-climate-evidence">
      <h4>Scientific observation evidence</h4>
      {error ? (
        <>
          <p role="alert" className="gf-profile-notice">{error}</p>
          <button type="button" onClick={() => { setError(""); setPage(null); setRevision(v => v + 1); }}>
            Retry evidence
          </button>
        </>
      ) : !page ? <p role="status">Loading climate evidence...</p> : (
        <>
          <p className="gf-profile-muted">{page.total} observation evidence relationships</p>
          {!page.items.length ? <p>No observation evidence linked to this report.</p> : (
            <div className="gf-profile-table-wrap">
              <table>
                <thead><tr><th>Source and variable</th><th>Value</th><th>Role</th><th>Quality</th><th>Period and provenance</th></tr></thead>
                <tbody>
                  {page.items.map(item => (
                    <tr key={item.observation_id}>
                      <td><strong>{item.variable_code}</strong><small>{item.source_code}</small><small>{item.evidence_type} · {item.model}</small><small>{item.local_date}</small></td>
                      <td>{climateNumber(item.value)} {item.unit}</td>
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

function PeriodTable({ periods, title }: { periods: ClimatePeriod[]; title: string }) {
  return <section className="gf-climate-card">
    <h4>{title}</h4>
    <div className="gf-profile-table-wrap">
      <table className="gf-climate-table">
        <thead><tr><th>Period</th><th>Coverage</th>{metricCodes.map(c=><th key={c}>{climateMetrics[c][0]} <small>{unitLabel(climateMetrics[c][1])}</small></th>)}</tr></thead>
        <tbody>{periods.map(p=><tr key={p.label}>
          <th scope="row">{p.label}<small>{p.start_date} – {p.end_date}</small></th>
          <td>{climateStatusLabels[p.status]}<small>{p.batch_calendar_days} / {p.expected_days} batch days</small></td>
          {metricCodes.map(c=><td key={c}>{climateNumber(p.metrics[c].value)}<small>{p.metrics[c].valid_days} / {p.expected_days} valid days</small></td>)}
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}

function SavedClimateReport({ target, profile, selection }: { target: ProfileTarget; profile: SelectedProfile; selection: ClimateRun }) {
  const [detail, setDetail] = useState<ClimateDetail | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getClimateReport(target, selection.id, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesClimateDetail(data, selection, target, profile)) throw new Error("Report mismatch");
        setDetail(data);
        setError("");
      } catch {
        if (!controller.signal.aborted) setError("The saved climate report could not be verified.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, profile, selection, revision]);
  if (error) return <><p role="alert" className="gf-profile-notice">{error}</p><button type="button" onClick={()=>{setDetail(null);setError("");setRevision(v=>v+1);}}>Retry report</button></>;
  if (!detail) return <p role="status">Loading saved climate report...</p>;
  const r = detail.report;
  const maxRain = Math.max(1,...r.monthly.map(p=>p.metrics.total_rainfall_mm.value ?? 0));
  return <>
    <div className="gf-profile-result gf-climate-report-heading">
      <div><h4>Historical climate · {r.assessment_year}</h4>
        <p className="gf-profile-muted">Executed: {dateText(detail.finished_at)} | Evidence cutoff: {dateText(detail.profile_cutoff)}</p>
        <p className="gf-profile-muted">{detail.evidence_count} unique observation evidence links</p>
      </div>
      <span className={`gf-decision-badge gf-decision-${r.analysis_status==="complete"?"ready":r.analysis_status==="partial"?"limited":"insufficient_data"}`}>{climateStatusLabels[r.analysis_status]} annual coverage</span>
    </div>
    <section className="gf-climate-card">
      <h4>Annual climate statistics</h4>
      <dl className="gf-climate-kpis">{metricCodes.map(c=>{
        const m=r.annual.metrics[c];
        return <div key={c}><dt>{climateMetrics[c][0]}</dt><dd>{climateNumber(m.value)}{m.value!==null && <small> {unitLabel(m.unit)}</small>}</dd><span className="gf-profile-muted">{m.valid_days} / {m.expected_days} valid days · {climateStatusLabels[m.status]}</span></div>;
      })}</dl>
      <p className="gf-profile-muted">Rainy day threshold: {climateNumber(r.rainy_day_threshold_mm)} mm. Annual period: {r.annual.start_date} – {r.annual.end_date}.</p>
    </section>
    <section className="gf-climate-card">
      <h4>Monthly rainfall</h4>
      <div className="gf-climate-rain" aria-label="Monthly rainfall in millimetres">
        {r.monthly.map(p=>{const v=p.metrics.total_rainfall_mm.value;return <div className="gf-climate-rain-row" key={p.label}>
          <span>{p.label.slice(5)}</span><div className="gf-climate-track">{v!==null && <div className="gf-climate-bar" style={{width:`${v/maxRain*100}%`}} />}</div><span>{v===null?"Unavailable":`${climateNumber(v)} mm`}</span>
        </div>;})}
      </div>
      <p className="gf-profile-muted">Blank bars indicate missing values or zero rainfall, distinguished by the numeric label.</p>
    </section>
    <PeriodTable title="Monthly climate statistics" periods={r.monthly}/>
    <section className="gf-climate-card">
      <h4>Seasonal coverage</h4>
      <dl className="gf-climate-kpis"><div><dt>Complete periods</dt><dd>{r.seasonal_summary.complete_periods}</dd></div><div><dt>Partial periods</dt><dd>{r.seasonal_summary.partial_periods}</dd></div><div><dt>No data</dt><dd>{r.seasonal_summary.no_data_periods}</dd></div></dl>
      <p>Five meteorological seasons intersect the selected year. DJF is labelled by its ending year. These are not local crop calendars or monsoon classifications. Cross-year statistics require all relevant daily evidence from the same saved batch.</p>
    </section>
    <PeriodTable title="Seasonal climate statistics" periods={r.seasonal}/>
    <details className="gf-climate-card">
      <summary>Scientific limitations and report provenance</summary>
      <ul>{r.limitations.map((line,i)=><li key={i}>{line}</li>)}</ul>
      <p>Batch: {r.source_provenance.selected_batch_id ?? "Unavailable"}</p>
      <p>Timezone: {r.source_provenance.timezone ?? "Unavailable"} · Batch dates: {r.source_provenance.batch_start_date ?? "Unavailable"} – {r.source_provenance.batch_end_date ?? "Unavailable"}</p>
      {r.source_provenance.sources.map(s=><article key={s.acquisition_id}><h5>{s.model} · {s.source_code}</h5><p>{s.provider} · Native nominal resolution {s.nominal_resolution_degrees}°</p><p>{s.attribution} {s.license_identifier}</p><p>Asset bytes not independently verified in this analysis.</p><p><code>{s.acquisition_id}</code></p></article>)}
      <p>Method: {detail.method_version}</p><p>Report SHA256: <code>{detail.report_sha256}</code></p>
      <p>Run ID: <code>{detail.id}</code></p>
    </details>
    <button type="button" aria-expanded={evidenceOpen} onClick={()=>setEvidenceOpen(v=>!v)}>{evidenceOpen?"Hide climate evidence":"Inspect climate evidence"}</button>
    {evidenceOpen && <EvidenceExplorer target={target} detail={detail}/>}
  </>;
}

export function ClimateAnalysisPanel({ target, profile }: { target: ProfileTarget; profile: SelectedProfile }) {
  const headingId = useId();
  const maxYear = cutoffYear(profile.as_of);
  const [year, setYear] = useState(String(Math.max(1950, maxYear - 1)));
  const [history, setHistory] = useState<ClimatePage<ClimateRun> | null>(null);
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
        const data = await getClimateHistory(target, profile.id, offset, controller.signal);
        if (controller.signal.aborted) return;
        if (!matchesClimateHistory(data, target, profile, offset)) throw new Error("History mismatch");
        setHistory(data);
        setSelected(data.items.some(x => x.id === preferredRun.current)
          ? preferredRun.current : data.items[0]?.id ?? "");
        preferredRun.current = "";
        setError("");
        setNeedsRefresh(false);
      } catch {
        if (!controller.signal.aborted) setError("Climate analysis history could not be verified. Refresh to retry.");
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

  const validYear = /^\d{1,4}$/.test(year) && validClimateYear(Number(year), profile.as_of);

  async function generate() {
    if (!confirmed || !validYear || !history || needsRefresh || generationLock.current) return;
    generationLock.current = true;
    setBusy(true);
    setConfirmed(false);
    setNotice("");
    try {
      const result = await generateClimateAnalysis(target, profile.id, Number(year));
      if (!alive.current) return;
      if (!matchesClimateGeneration(result, target, profile, Number(year))) throw new Error("Generation response mismatch");
      preferredRun.current = result.id;
      setNotice("New climate report saved. Previous reports are preserved.");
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
    <section className="gf-decision-panel gf-climate-panel" aria-labelledby={headingId}>
      <header className="gf-profile-header">
        <div>
          <h3 id={headingId}>Climate Analytical Intelligence</h3>
          <p className="gf-profile-muted">Saved profile version {profile.version} | Boundary version {target.boundaryVersion}</p>
        </div>
        <button type="button" disabled={busy} onClick={refresh}>Refresh climate reports</button>
      </header>
      <p className="gf-decision-warning">Historical gridded reanalysis statistics from saved evidence. Not direct field measurements, a forecast, a climate normal, a trend assessment or an irrigation recommendation.</p>
      {error && <p role="alert" className="gf-profile-notice">{error}</p>}
      {notice && <p role="status" className="gf-profile-notice">{notice}</p>}
      {!history && !error && <p role="status">Loading climate report history...</p>}
      {history && (
        <>
          <section className="gf-climate-card">
            <h4>Generate a climate report</h4>
            <div className="gf-climate-form">
              <label>Assessment year
                <input type="number" min={1950} max={maxYear} step={1} value={year} disabled={busy}
                  aria-invalid={!validYear} onChange={e => { setYear(e.target.value); setConfirmed(false); }} />
              </label>
            </div>
            {!validYear && <p role="alert">Enter a calendar year between 1950 and {maxYear}.</p>}
            <label className="gf-profile-check">
              <input type="checkbox" checked={confirmed} disabled={busy || needsRefresh || !validYear}
                onChange={e => setConfirmed(e.target.checked)} />
              Create a new saved report using this profile's stored evidence
            </label>
            <div className="gf-climate-generate">
              <button type="button" className="gf-profile-primary"
                disabled={!confirmed || !validYear || busy || needsRefresh} onClick={() => void generate()}>
                {busy ? "Generating climate report..." : "Generate climate report"}
              </button>
              <p className="gf-profile-muted">No new external provider data is fetched. Incomplete periods or variables are withheld. No missing day is treated as zero.</p>
            </div>
          </section>
          <section className="gf-climate-card gf-climate-history">
            <h4>Saved climate reports</h4>
            {history.items.length ? (
              <label>Select report
                <select value={selected} disabled={busy} onChange={e => setSelected(e.target.value)}>
                  {history.items.map(item => (
                    <option key={item.id} value={item.id}>
                      {item.assessment_year} | {climateStatusLabels[item.analysis_status]} | {dateText(item.finished_at)}
                    </option>
                  ))}
                </select>
              </label>
            ) : <p>No climate report on this page for the saved profile.</p>}
            <div className="gf-profile-actions">
              <button type="button" disabled={busy || offset === 0} onClick={() => move(Math.max(0, offset - history.limit))}>Newer reports</button>
              <span>{history.total} saved reports</span>
              <button type="button" disabled={busy || offset + history.items.length >= history.total} onClick={() => move(offset + history.limit)}>Older reports</button>
            </div>
          </section>
        </>
      )}
      {selection && <SavedClimateReport key={selection.id} target={target} profile={profile} selection={selection} />}
    </section>
  );
}
