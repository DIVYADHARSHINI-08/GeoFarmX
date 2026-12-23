import { ClimateAnalysisPanel } from "./ClimateAnalysisPanel";
import { CropAnalysisPanel } from "./CropAnalysisPanel";
import { GeoDecisionPanel } from "./GeoDecisionPanel";
import { ProfileAgricultureEvidence } from "./ProfileAgricultureEvidence";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  generateProfile, getProfile, getProfileEvidence, getProfileHistory, profileSections,
} from "../../api/profile";
import type {
  Disposition, ProfileDetail, ProfileEvidencePage, ProfileHeader,
  ProfileHistory, ProfileTarget, SectionName, SectionSnapshot,
} from "../../api/profile";
import {
  dateText, evidencePercentage, matchesProfileTarget, profileStatusLabel, record, records, valueText,
} from "./profileDisplay";
import "../../styles/farm-profile.css";

const labels: Record<SectionName, string> = {
  location: "Location", agricultural: "Agricultural context", soil: "Soil",
  terrain: "Terrain", weather: "Weather forecast", climate: "Historical climate",
  vegetation: "Satellite vegetation", hydrology: "Watershed context",
};
const dispositionLabels: Record<Disposition, string> = {
  usable: "Usable", reference_only: "Reference only", missing: "Missing", excluded: "Excluded",
};

type Metric = [string, string];
function measurement(value: unknown, unit: unknown): string {
  const label = valueText(value);
  return label === "Unavailable" || typeof unit !== "string" || !unit ? label : `${label} ${unit}`;
}

function sectionMetrics(name: SectionName, section: SectionSnapshot): Metric[] {
  const d = section.data;
  switch (name) {
    case "location": {
      const admin = record(record(d.administrative_context).region);
      return [
        ["Area", measurement(d.area_hectares, "ha")],
        ["Country", valueText(admin.country)], ["State", valueText(admin.state)],
        ["District", valueText(admin.district)],
      ];
    }
    case "agricultural":
      return [
        ["Recorded seasons", valueText(records(d.seasons).length)],
        ["Cultivation records", valueText(records(d.cultivation_records).length)],
        ...records(d.cultivation_records).map((r): Metric => [
          valueText(r.crop_name), `${valueText(r.reported_status)} · ${valueText(r.irrigation_method)}`,
        ]),
      ];
    case "soil":
    case "terrain":
      return Object.entries(record(d.indicators)).map(([code, raw]): Metric => {
        const i = record(raw);
        return [code, i.disposition === "usable" ? measurement(i.value, i.unit) : "Unavailable"];
      });
    case "weather":
      return [
        ["Usable at snapshot cutoff", valueText(d.current_observation_count)],
        ["Expired at snapshot cutoff", valueText(d.expired_observation_count)],
        ["Forecast at cutoff", d.current_forecast_available === true ? "Available then" : "Unavailable"],
      ];
    case "climate": {
      const summary = record(d.summary);
      const annual = records(summary.annual);
      const recent = annual[annual.length - 1];
      const metrics: Metric[] = [
        ["Period", `${valueText(summary.start_date)} — ${valueText(summary.end_date)}`],
        ["Daily records", valueText(summary.daily_record_count)],
      ];
      if (recent) {
        metrics.push(["Annual summary", valueText(recent.label)]);
        for (const [key, raw] of Object.entries(record(recent.metrics))) {
          const m = record(raw);
          metrics.push([key.replaceAll("_", " "), m.status === "complete" ? measurement(m.value, m.unit) : "Unavailable"]);
        }
      }
      return metrics;
    }
    case "vegetation":
      return [
        ["Scenes", valueText(d.scene_count)],
        ["Usable scenes", valueText(d.usable_scene_count)],
        ...records(d.history).map((r): Metric => [
          dateText(r.acquisition_time),
          r.disposition === "usable" ? `Mean NDVI ${valueText(r.mean_ndvi, 4)}` : "Unavailable",
        ]),
      ];
    case "hydrology":
      return records(d.levels).flatMap((r): Metric[] => [
        [`Level ${valueText(r.level)} coverage`, measurement(r.combined_coverage_percent, "%")],
        ["Dominant basin", valueText(r.dominant_basin_id)],
      ]);
  }
}

function SectionCard({ name, section }: { name: SectionName; section: SectionSnapshot }) {
  const metrics = sectionMetrics(name, section);
  const provenance = records(section.data.provenance);
  return (
    <article className="gf-profile-section">
      <div className="gf-profile-section-top">
        <h4>{labels[name]}</h4>
        <span className={`gf-profile-status gf-profile-status-${section.status}`}>{profileStatusLabel(section.status)}</span>
      </div>
      <p className="gf-profile-muted">
        {section.evidence_counts.usable.toLocaleString("en-IN")} usable · {section.evidence_counts.linked.toLocaleString("en-IN")} linked
        {section.context_references.length > 0 && ` · ${section.context_references.length} context references`}
      </p>
      {metrics.length > 0 && (
        <dl className="gf-profile-metrics">
          {metrics.map(([key, value], i) => (
            <div key={`${key}-${i}`}><dt>{key}</dt><dd>{value}</dd></div>
          ))}
        </dl>
      )}
      {name === "agricultural" && (
        <ProfileAgricultureEvidence data={section.data} />
      )}

      <details>
        <summary>Sources and limitations</summary>
        <p className="gf-profile-muted">{section.source_codes.join(" · ") || "No environmental observations linked"}</p>
        {section.context_references.map(ref => (
          <div className="gf-profile-source" key={`${ref.reference_type}-${ref.reference_id}`}>
            <strong>{ref.source_code ?? ref.reference_type}</strong>
            {ref.dataset_version && <p>Version: {ref.dataset_version}</p>}
            {ref.license_identifier && <p>Licence: {ref.license_identifier}</p>}
            {ref.attribution && <p>{ref.attribution}</p>}
            {ref.checksum_sha256 && <p>SHA-256: <code>{ref.checksum_sha256}</code></p>}
          </div>
        ))}
        {provenance.map((p, index) => (
          <div className="gf-profile-source" key={index}>
            <strong>{valueText(p.source_code)}</strong>
            <p>{valueText(p.provider)} · {valueText(p.dataset_version)}</p>
            {p.license_identifier != null && <p>Licence: {valueText(p.license_identifier)}</p>}
            {p.attribution != null && <p>{valueText(p.attribution)}</p>}
            {p.payload_sha256 != null && <p>SHA-256: <code>{valueText(p.payload_sha256)}</code></p>}
          </div>
        ))}
        <ul className="gf-profile-limitations">{section.limitations.map(note => <li key={note}>{note}</li>)}</ul>
      </details>
    </article>
  );
}

function EvidenceInspector({ target, profileId }: { target: ProfileTarget; profileId: string }) {
  const [section, setSection] = useState<SectionName | "">("");
  const [disposition, setDisposition] = useState<Disposition | "">("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ProfileEvidencePage | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const result = await getProfileEvidence(target, profileId, {
          offset, section: section || undefined, disposition: disposition || undefined,
        }, controller.signal);
        if (controller.signal.aborted) return;
        if (result.profile_id !== profileId || result.field_boundary_id !== target.boundaryId ||
          result.items.some(item => item.field_boundary_id !== target.boundaryId)) {
          throw new Error("Evidence boundary mismatch.");
        }
        setPage(result);
        setError("");
      } catch {
        if (!controller.signal.aborted) setError("Evidence could not be retrieved.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, profileId, section, disposition, offset]);
  const resetPage = () => { setOffset(0); setPage(null); setError(""); };
  const movePage = (next: number) => { setOffset(next); setPage(null); setError(""); };
  return (
    <section className="gf-profile-evidence">
      <h4>Evidence explorer</h4>
      <p className="gf-profile-muted">Screening metadata for this saved version; raw observations are not downloaded here.</p>
      <div className="gf-profile-controls">
        <label>Section
          <select value={section} onChange={e => { setSection(e.target.value as SectionName | ""); resetPage(); }}>
            <option value="">All sections</option>
            {profileSections.map(n => <option key={n} value={n}>{labels[n]}</option>)}
          </select>
        </label>
        <label>Classification
          <select value={disposition} onChange={e => { setDisposition(e.target.value as Disposition | ""); resetPage(); }}>
            <option value="">All evidence</option>
            {Object.entries(dispositionLabels).map(([key, value]) => <option key={key} value={key}>{value}</option>)}
          </select>
        </label>
      </div>
      {error ? <p role="alert" className="gf-profile-notice">{error} Change a filter to retry.</p>
        : !page ? <p role="status">Loading evidence…</p>
        : <>
          <p className="gf-profile-muted">{page.total.toLocaleString("en-IN")} matching observations</p>
          <div className="gf-profile-table-wrap">
            <table>
              <thead><tr><th>Variable / source</th><th>Classification</th><th>Quality / role</th><th>Validity / reason</th></tr></thead>
              <tbody>
                {page.items.map(item => (
                  <tr key={item.observation_id}>
                    <td><strong>{item.variable_code}</strong><small>{item.source_code}</small><small>{item.unit ?? "No unit"} · {item.evidence_type}</small></td>
                    <td>{dispositionLabels[item.disposition]}</td>
                    <td>{item.quality_status}<small>{item.evidence_role}</small><small>{item.spatial_support}</small></td>
                    <td>{item.valid_from ? dateText(item.valid_from) : "Static evidence"}{item.valid_to && <small>To: {dateText(item.valid_to)}</small>}{item.reason && <small>{item.reason}</small>}
                      <details><summary>Evidence ID</summary><small>{item.observation_id}</small><small>Acquisition: {item.acquisition_id}</small></details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!page.items.length && <p>No matching evidence.</p>}
          </div>
          <div className="gf-profile-actions">
            <button type="button" disabled={offset === 0} onClick={() => movePage(Math.max(0, offset - page.limit))}>Previous page</button>
            <span>{page.items.length ? offset + 1 : 0}–{offset + page.items.length} of {page.total}</span>
            <button type="button" disabled={!page.has_more} onClick={() => movePage(offset + page.items.length)}>Next page</button>
          </div>
        </>}
    </section>
  );
}

export function FarmProfilePanel({ farmId, fieldId, boundaryId, boundaryVersion }: ProfileTarget) {
  const target = useMemo(() => ({ farmId, fieldId, boundaryId, boundaryVersion }), [farmId, fieldId, boundaryId, boundaryVersion]);
  const [history, setHistory] = useState<ProfileHistory | null>(null);
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState<ProfileDetail | null>(null);
  const [revision, setRevision] = useState(0);
  const [historyError, setHistoryError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [olderBusy, setOlderBusy] = useState(false);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const alive = useRef(true);
  const generationLock = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const result = await getProfileHistory(target, 0, controller.signal);
        if (controller.signal.aborted) return;
        if (result.field_boundary_id !== target.boundaryId ||
          result.items.some(item => item.field_boundary_id !== target.boundaryId)) {
          throw new Error("Profile history boundary mismatch");
        }
        setHistory(result);
        setSelected(result.items[0]?.id ?? "");
        setHistoryError("");
        setDetailError("");
        setNeedsRefresh(false);
      } catch {
        if (!controller.signal.aborted) setHistoryError("Profile history could not be loaded. Refresh to retry.");
      }
    }
    void load();
    return () => controller.abort();
  }, [target, revision]);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    async function load() {
      try {
        const result = await getProfile(target, selected, controller.signal);
        if (controller.signal.aborted) return;
        if (result.id !== selected || !matchesProfileTarget(result, target)) {
          throw new Error("Profile identity mismatch.");
        }
        setDetail(result);
        setDetailError("");
      } catch {
        if (!controller.signal.aborted) setDetailError("Stored profile could not be loaded.");
      }
    }
    void load();
    return () => controller.abort();
  }, [selected, target, revision]);

  function refresh() {
    setHistory(null); setDetail(null); setSelected(""); setHistoryError(""); setDetailError("");
    setConfirmed(false); setEvidenceOpen(false); setRevision(n => n + 1);
  }

  async function older() {
    if (!history?.has_more || olderBusy || busy) return;
    setOlderBusy(true);
    try {
      const next = await getProfileHistory(target, history.offset + history.limit);
      if (!alive.current) return;
      if (next.field_boundary_id !== boundaryId || next.items.some(item => item.field_boundary_id !== boundaryId)) {
        throw new Error("Profile history boundary mismatch");
      }
      if (!next.items.length && next.has_more) throw new Error("Invalid history page");
      const merged = new Map<string, ProfileHeader>();
      [...history.items, ...next.items].forEach(item => merged.set(item.id, item));
      setHistory({ ...next, items: [...merged.values()] });
    } catch {
      if (alive.current) setNotice("Older versions could not be loaded.");
    } finally {
      if (alive.current) setOlderBusy(false);
    }
  }

  async function generate() {
    if (!confirmed || generationLock.current || needsRefresh || !history || olderBusy) return;
    generationLock.current = true;
    setBusy(true); setConfirmed(false); setNotice("");
    try {
      const result = await generateProfile(target);
      if (!alive.current) return;
      if (result.field_boundary_id !== boundaryId || result.external_acquisition_performed !== false ||
        result.previous_versions_preserved !== true || result.decision_readiness_assessed !== false) {
        throw new Error("Generation response could not be verified.");
      }
      setNotice(`Profile version ${result.version} saved. Previous versions are preserved.`);
      refresh();
    } catch {
      if (alive.current) {
        setNeedsRefresh(true);
        setNotice("Generation result could not be confirmed. Refresh history before trying again; a version may already exist.");
      }
    } finally {
      generationLock.current = false;
      if (alive.current) setBusy(false);
    }
  }

  const current = detail?.id === selected ? detail : null;
  const quality = current?.quality_summary;
  const percentage = quality ? evidencePercentage(quality.usable_observation_count, quality.linked_observation_count) : null;

  return (
    <section className="gf-profile-panel" aria-labelledby="gf-profile-heading">
      <header className="gf-profile-header">
        <div><h3 id="gf-profile-heading">Unified Farm Profile</h3><p className="gf-profile-muted">Saved, versioned intelligence for boundary version {boundaryVersion}</p></div>
        <button type="button" disabled={busy || olderBusy} onClick={refresh}>Refresh history</button>
      </header>
      {historyError && <p className="gf-profile-notice" role="alert">{historyError}</p>}
      {notice && <p className="gf-profile-notice" role="status">{notice}</p>}
      {!history && !historyError && <p role="status">Loading profile history…</p>}
      {history && (
        <div className="gf-profile-controls">
          {history.items.length > 0 ? (
            <label>Saved version
              <select value={selected} disabled={busy} onChange={e => { setSelected(e.target.value); setDetail(null); setDetailError(""); setEvidenceOpen(false); }}>
                {history.items.map(item => <option key={item.id} value={item.id}>Version {item.version} · {item.status} · {dateText(item.as_of)}</option>)}
              </select>
            </label>
          ) : <p>No profile has been saved for this boundary.</p>}
          {history.has_more && <button type="button" disabled={olderBusy || busy} onClick={() => void older()}>{olderBusy ? "Loading…" : "Load older versions"}</button>}
          <div className="gf-profile-generate">
            <label className="gf-profile-check"><input type="checkbox" checked={confirmed} disabled={busy || needsRefresh} onChange={e => setConfirmed(e.target.checked)} /> Create a new saved version using stored evidence</label>
            <button type="button" className="gf-profile-primary" disabled={!confirmed || busy || needsRefresh || olderBusy} onClick={() => void generate()}>{busy ? "Generating…" : "Generate profile"}</button>
          </div>
        </div>
      )}
      <p className="gf-profile-muted">Generation does not fetch new provider data. A saved profile is not a current forecast or a crop recommendation.</p>
      {selected && !current && !detailError && <p role="status">Loading saved profile…</p>}
      {detailError && <p className="gf-profile-notice" role="alert">{detailError} Refresh history to retry.</p>}
      {current && quality && <>
        <div className="gf-profile-result">
          <div><strong>Version {current.version} · {current.status}</strong><p className="gf-profile-muted">Snapshot: {dateText(current.as_of)}</p></div>
          <span className="gf-profile-status gf-profile-status-partial">{quality.decision_readiness_assessed ? "See decision assessment separately" : "See GeoDecision readiness below"}</span>
        </div>
        <div className="gf-profile-kpis">
          {[["Linked evidence", quality.linked_observation_count], ["Usable", quality.usable_observation_count],
            ["Reference only", quality.reference_only_observation_count], ["Missing", quality.missing_observation_count],
            ["Excluded", quality.excluded_observation_count]].map(([label, count]) => (
            <div key={label}><span>{label}</span><strong>{valueText(count)}</strong></div>
          ))}
        </div>
        <div className="gf-profile-coverage">
          <div><span>Usable evidence at cutoff</span><strong>{percentage === null ? "Unavailable" : `${valueText(percentage)}%`}</strong></div>
          {percentage !== null && <progress max={100} value={percentage} aria-label="Usable evidence percentage" />}
          <p className="gf-profile-muted">{quality.available_section_count} of {quality.section_count} sections available. Evidence availability is not prediction accuracy.</p>
        </div>
        <div className="gf-profile-grid">
          {profileSections.map(name => <SectionCard key={name} name={name} section={current.sections[name]} />)}
        </div>
        <details><summary>Snapshot interpretation and data quality</summary>
          <p>{quality.interpretation}</p>
          <ul className="gf-profile-limitations">{current.interpretation_limitations.map(item => <li key={item}>{item}</li>)}</ul>
        </details>
        <button type="button" aria-expanded={evidenceOpen} onClick={() => setEvidenceOpen(v => !v)}>{evidenceOpen ? "Hide evidence explorer" : "Inspect profile evidence"}</button>
        {evidenceOpen && <EvidenceInspector key={current.id} target={target} profileId={current.id} />}
        <GeoDecisionPanel
          key={current.id}
          target={target}
          profile={current}
        />
        <CropAnalysisPanel
          key={`crop-${current.id}-${target.boundaryId}-${target.boundaryVersion}`}
          target={target}
          profile={current}
        />
        <ClimateAnalysisPanel
          key={`climate-${current.id}-${target.boundaryId}-${target.boundaryVersion}`}
          target={target}
          profile={current}
        />
      </>}
    </section>
  );
}
