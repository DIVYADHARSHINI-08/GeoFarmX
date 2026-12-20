import { useEffect, useId, useRef, useState } from "react";

import {
  decisionServices,
  generateDecision,
  getDecisionEvidence,
  getDecisionHistory,
  getDecisionReport,
  getDecisionResults,
} from "../../api/decision";

import type {
  DecisionEvidencePage,
  DecisionHistory,
  DecisionReport,
  DecisionResult,
} from "../../api/decision";

import type { ProfileTarget } from "../../api/profile";

import {
  matchesDecisionEvidence,
  matchesDecisionReport,
  matchesDecisionResults,
  matchesDecisionRun,
  readinessLabels,
  readinessSummary,
  serviceLabels,
  validCount,
} from "./decisionDisplay";

import type { SelectedProfile } from "./decisionDisplay";

import { dateText, valueText } from "./profileDisplay";

import "../../styles/geo-decision.css";


function EvidenceExplorer({
  target,
  result,
}: {
  target: ProfileTarget;
  result: DecisionResult;
}) {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<DecisionEvidencePage | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const data = await getDecisionEvidence(
          target,
          result.analysis_run_id,
          result.id,
          offset,
          controller.signal,
        );

        if (controller.signal.aborted) return;

        if (!matchesDecisionEvidence(data, result, offset)) {
          throw new Error("Evidence identity mismatch.");
        }

        setPage(data);
        setError("");
      } catch {
        if (!controller.signal.aborted) {
          setError("Decision evidence could not be verified.");
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [target, result, offset, revision]);

  function move(next: number) {
    setPage(null);
    setError("");
    setOffset(next);
  }

  function retry() {
    setPage(null);
    setError("");
    setRevision(value => value + 1);
  }

  return (
    <section className="gf-profile-evidence">
      <h4>{serviceLabels[result.service_code]} evidence</h4>

      {error ? (
        <>
          <p role="alert" className="gf-profile-notice">{error}</p>
          <button type="button" onClick={retry}>Retry evidence</button>
        </>
      ) : !page ? (
        <p role="status">Loading decision evidence...</p>
      ) : (
        <>
          <p className="gf-profile-muted">
            {valueText(page.total)} evidence relationships
          </p>

          {!page.items.length ? (
            <p>No observation evidence linked to this result.</p>
          ) : (
            <div className="gf-profile-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Source and variable</th>
                    <th>Evidence role</th>
                    <th>Quality</th>
                    <th>Explanation</th>
                  </tr>
                </thead>
                <tbody>
                  {page.items.map(item => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.variable_code}</strong>
                        <small>{item.source_code}</small>
                        <small>{item.evidence_type}</small>
                        <details>
                          <summary>Observation ID</summary>
                          <small>{item.observation_id}</small>
                        </details>
                      </td>
                      <td>{item.evidence_role}</td>
                      <td>{item.quality_status}</td>
                      <td>{item.explanation ?? "Unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="gf-profile-actions">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => move(Math.max(0, offset - page.limit))}
            >
              Previous page
            </button>

            <span>
              {page.total ? offset + 1 : 0}
              {" - "}
              {offset + page.items.length}
              {" of "}
              {valueText(page.total)}
            </span>

            <button
              type="button"
              disabled={offset + page.items.length >= page.total}
              onClick={() => move(offset + page.limit)}
            >
              Next page
            </button>
          </div>
        </>
      )}
    </section>
  );
}


function ReadinessReport({
  target,
  profile,
  runId,
}: {
  target: ProfileTarget;
  profile: SelectedProfile;
  runId: string;
}) {
  const [report, setReport] = useState<DecisionReport | null>(null);
  const [results, setResults] = useState<DecisionResult[]>([]);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [evidenceId, setEvidenceId] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const [detail, decisions] = await Promise.all([
          getDecisionReport(target, runId, controller.signal),
          getDecisionResults(target, runId, controller.signal),
        ]);

        if (controller.signal.aborted) return;

        if (
          !matchesDecisionReport(detail, target, profile, runId) ||
          !matchesDecisionResults(decisions, detail)
        ) {
          throw new Error("Decision report identity or evidence mismatch.");
        }

        setReport(detail);
        setResults(decisions);
        setError("");
      } catch {
        if (!controller.signal.aborted) {
          setError("The saved readiness assessment could not be verified.");
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [target, profile, runId, revision]);

  if (error) {
    return (
      <>
        <p role="alert" className="gf-profile-notice">{error}</p>
        <button
          type="button"
          onClick={() => {
            setError("");
            setReport(null);
            setEvidenceId("");
            setRevision(value => value + 1);
          }}
        >
          Retry report
        </button>
      </>
    );
  }

  if (!report) {
    return <p role="status">Loading saved readiness assessment...</p>;
  }

  const summary = readinessSummary(report.assessments);

  if (!summary) {
    return <p role="alert">Invalid readiness summary.</p>;
  }

  const evidence = results.find(item => item.id === evidenceId);

  return (
    <>
      <div className="gf-profile-result">
        <div>
          <strong>Saved assessment</strong>
          <p className="gf-profile-muted">
            Executed: {dateText(report.finished_at)}
          </p>
          <p className="gf-profile-muted">
            Evidence cutoff: {dateText(report.profile_cutoff)}
          </p>
        </div>
        <span className="gf-decision-badge gf-decision-ready">
          Report verified
        </span>
      </div>

      <div className="gf-decision-summary">
        {Object.entries(summary).map(([status, count]) => (
          <div key={status}>
            <span>
              {readinessLabels[status as keyof typeof readinessLabels]}
            </span>
            <strong className={`gf-decision-text-${status}`}>
              {count}
            </strong>
          </div>
        ))}
      </div>

      <div className="gf-decision-grid">
        {decisionServices.map(code => {
          const assessment = report.assessments.find(
            item => item.service_code === code,
          );

          const result = results.find(
            item => item.service_code === code,
          );

          if (!assessment || !result) return null;

          return (
            <article
              className="gf-decision-service"
              key={code}
            >
              <div className="gf-profile-section-top">
                <h4>{serviceLabels[code]}</h4>

                <span className={`gf-decision-badge gf-decision-${assessment.status}`}>
                  {readinessLabels[assessment.status]}
                </span>
              </div>

              <p className="gf-decision-scope">
                {assessment.analysis_scope}
              </p>

              <p className="gf-profile-muted">
                {valueText(result.evidence_count)} observation evidence relationships
              </p>

              <details>
                <summary>Readiness requirements</summary>

                <div className="gf-decision-checks">
                  {assessment.checks.map((check, index) => (
                    <div key={`${check.code}-${index}`}>
                      <div className="gf-profile-section-top">
                        <strong>{check.code.replaceAll("_", " ")}</strong>
                        <span className={`gf-decision-check gf-decision-check-${check.status}`}>
                          {check.status.replaceAll("_", " ")}
                        </span>
                      </div>

                      <p>{check.explanation}</p>

                      <small>
                        {check.observation_count} observation references
                        {" | "}
                        {check.context_reference_count} context references
                      </small>

                      {check.context_reference_ids.length > 0 && (
                        <details>
                          <summary>Context reference IDs</summary>
                          {check.context_reference_ids.map(id => (
                            <p key={id}><code>{id}</code></p>
                          ))}
                        </details>
                      )}
                    </div>
                  ))}
                </div>
              </details>

              <details>
                <summary>Scientific limitations</summary>
                <ul className="gf-profile-limitations">
                  {assessment.limitations.map((note, index) => (
                    <li key={index}>{note}</li>
                  ))}
                </ul>
              </details>

              <button
                type="button"
                aria-expanded={evidenceId === result.id}
                onClick={() => setEvidenceId(
                  previous => previous === result.id ? "" : result.id,
                )}
              >
                {evidenceId === result.id
                  ? "Hide decision evidence"
                  : "Inspect decision evidence"}
              </button>
            </article>
          );
        })}
      </div>

      {evidence && (
        <EvidenceExplorer
          key={evidence.id}
          target={target}
          result={evidence}
        />
      )}

      <details>
        <summary>Assessment provenance</summary>
        <dl className="gf-profile-metrics">
          <div>
            <dt>Readiness policy</dt>
            <dd>{report.policy_version}</dd>
          </div>
          <div>
            <dt>Analysis run</dt>
            <dd><code>{report.id}</code></dd>
          </div>
          <div>
            <dt>Stored report SHA256</dt>
            <dd><code>{report.stored_report_sha256}</code></dd>
          </div>
        </dl>
      </details>
    </>
  );
}


export function GeoDecisionPanel({
  target,
  profile,
}: {
  target: ProfileTarget;
  profile: SelectedProfile;
}) {
  const headingId = useId();

  const [history, setHistory] = useState<DecisionHistory | null>(null);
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

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const data = await getDecisionHistory(
          target,
          profile.id,
          offset,
          controller.signal,
        );

        if (controller.signal.aborted) return;

        if (
          !validCount(data.total) ||
          data.offset !== offset ||
          data.limit !== 20 ||
          !Array.isArray(data.items) ||
          data.items.length !== Math.max(
            0,
            Math.min(data.limit, data.total - offset),
          ) ||
          new Set(data.items.map(item => item.id)).size !== data.items.length ||
          !data.items.every(item =>
            matchesDecisionRun(item, target, profile)
          )
        ) {
          throw new Error("Invalid decision history.");
        }

        setHistory(data);
        setSelected(data.items[0]?.id ?? "");
        setError("");
        setNeedsRefresh(false);
      } catch {
        if (!controller.signal.aborted) {
          setError("Decision history could not be retrieved. Refresh to retry.");
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [target, profile, offset, revision]);

  function refresh() {
    setHistory(null);
    setSelected("");
    setError("");
    setConfirmed(false);
    setOffset(0);
    setRevision(value => value + 1);
  }

  function move(next: number) {
    setHistory(null);
    setSelected("");
    setError("");
    setConfirmed(false);
    setOffset(next);
  }

  async function generate() {
    if (
      !confirmed ||
      !history ||
      needsRefresh ||
      generationLock.current
    ) return;

    generationLock.current = true;

    setBusy(true);
    setConfirmed(false);
    setNotice("");

    try {
      const result = await generateDecision(
        target,
        profile.id,
      );

      if (!alive.current) return;

      if (
        !matchesDecisionRun(result, target, profile) ||
        result.decision_result_count !== 5 ||
        !validCount(result.decision_evidence_count) ||
        !/^[a-f0-9]{64}$/.test(result.stored_report_sha256) ||
        result.decision_readiness_assessed !== true ||
        result.previous_runs_preserved !== true ||
        result.prediction_performed !== false ||
        result.crop_recommendations_generated !== false ||
        result.external_acquisition_performed !== false
      ) {
        throw new Error("Generation response could not be verified.");
      }

      setNotice(
        "A new readiness assessment was saved. Previous assessments are preserved.",
      );

      refresh();
    } catch {
      if (alive.current) {
        setNeedsRefresh(true);
        setNotice(
          "Generation could not be confirmed. A run may already exist. Refresh history and verify the outcome before submitting again.",
        );
      }
    } finally {
      generationLock.current = false;
      if (alive.current) setBusy(false);
    }
  }

  return (
    <section
      className="gf-decision-panel"
      aria-labelledby={headingId}
    >
      <header className="gf-profile-header">
        <div>
          <h3 id={headingId}>GeoDecision Intelligence</h3>
          <p className="gf-profile-muted">
            Saved profile version {profile.version}
            {" | "}
            Boundary version {target.boundaryVersion}
          </p>
        </div>

        <button
          type="button"
          disabled={busy}
          onClick={refresh}
        >
          Refresh assessments
        </button>
      </header>

      <p className="gf-decision-warning">
        Readiness reflects available evidence at the saved profile
        cutoff. It is not prediction accuracy, a crop recommendation,
        or approval to perform an agricultural action.
      </p>

      {error && (
        <p className="gf-profile-notice" role="alert">{error}</p>
      )}

      {notice && (
        <p className="gf-profile-notice" role="status">{notice}</p>
      )}

      {!history && !error && (
        <p role="status">Loading assessment history...</p>
      )}

      {history && (
        <>
          <div className="gf-decision-controls">
            {history.items.length > 0 ? (
              <label>
                Saved assessment
                <select
                  value={selected}
                  disabled={busy}
                  onChange={event => setSelected(event.target.value)}
                >
                  {history.items.map(item => (
                    <option key={item.id} value={item.id}>
                      {dateText(item.finished_at)}
                      {" | "}
                      {item.policy_version}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <p>No readiness assessment has been saved for this profile.</p>
            )}

            <label className="gf-decision-confirm">
              <input
                type="checkbox"
                checked={confirmed}
                disabled={busy || needsRefresh}
                onChange={event => setConfirmed(event.target.checked)}
              />
              Create a new assessment using this saved profile
            </label>

            <button
              type="button"
              className="gf-profile-primary"
              disabled={!confirmed || busy || needsRefresh}
              onClick={() => void generate()}
            >
              {busy ? "Assessing readiness..." : "Assess readiness"}
            </button>
          </div>

          <p className="gf-profile-muted">
            A new assessment preserves earlier runs and does not
            retrieve external provider data.
          </p>

          {history.total > history.limit && (
            <div className="gf-profile-actions">
              <button
                type="button"
                disabled={busy || offset === 0}
                onClick={() => move(Math.max(0, offset - history.limit))}
              >
                Newer assessments
              </button>

              <span>{valueText(history.total)} saved assessments</span>

              <button
                type="button"
                disabled={busy || offset + history.items.length >= history.total}
                onClick={() => move(offset + history.limit)}
              >
                Older assessments
              </button>
            </div>
          )}
        </>
      )}

      {selected && (
        <ReadinessReport
          key={selected}
          target={target}
          profile={profile}
          runId={selected}
        />
      )}
    </section>
  );
}
