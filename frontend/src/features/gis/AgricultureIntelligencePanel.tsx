import { useEffect, useMemo, useRef, useState } from "react";

import {
  acquireAgriculture,
  agriculturePageSize,
  getAgricultureHistory,
  getAgricultureObservations,
  getAgricultureProvenance,
  supportedCrops,
} from "../../api/agriculture";

import type {
  AgricultureAcquisition,
  AgricultureObservation,
  AgricultureProvenance,
  AgricultureTarget,
  CropCode,
} from "../../api/agriculture";

import {
  acquisitionMatches,
  coveragePercent,
  formatAgriculture,
  managementLabel,
  observationMatches,
  provenanceMatches,
  suitabilityValue,
} from "./agricultureDisplay";

import "../../styles/agriculture-intelligence.css";

function ObservationCard({
  observation,
}: {
  observation: AgricultureObservation;
}) {
  const index = suitabilityValue(observation);
  const coverage = coveragePercent(observation.valid_area_fraction);

  return (
    <article className="gf-ag-card">
      <div className="gf-ag-grid">
        <div className="gf-ag-metric">
          <span>Regional suitability index</span>
          <strong>
            {index === null ? "Withheld" : `${formatAgriculture(index)} / 100`}
          </strong>
          {index !== null && (
            <progress max={100} value={index}
              aria-label="Regional suitability index" />
          )}
        </div>

        <div className="gf-ag-metric">
          <span>Valid field coverage</span>
          <strong>
            {coverage === null ? "Unavailable" : `${formatAgriculture(coverage)}%`}
          </strong>
          {coverage !== null && (
            <progress max={100} value={coverage}
              aria-label="Valid field coverage" />
          )}
        </div>

        <div className="gf-ag-metric">
          <span>Valid / native cells</span>
          <strong>
            {observation.valid_cell_count} / {observation.native_cell_count}
          </strong>
        </div>

        <div className="gf-ag-metric">
          <span>Field area</span>
          <strong>
            {formatAgriculture(observation.field_area_m2 / 10000)} ha
          </strong>
        </div>
      </div>

      <div className="gf-ag-details">
        <p>Quality status: {observation.quality_status}</p>
        <p>Value status: {observation.value_status}</p>
        <p>Evidence type: {observation.evidence_type}</p>
        <p>Decision readiness: {
          observation.decision_readiness_assessed
            ? "See separate assessment"
            : "Not assessed"
        }</p>

        {observation.missing_reason && (
          <p role="status">{observation.missing_reason}</p>
        )}
      </div>

      {observation.class_distribution.length > 0 && (
        <div className="gf-ag-distribution">
          <h4>Native suitability class distribution</h4>

          {observation.class_distribution.map(item => (
            <div key={item.class_code} className="gf-ag-class">
              <div className="gf-ag-row">
                <span>Class {item.class_code} - {item.class_label}</span>
                <strong>{formatAgriculture(item.field_coverage_percent)}%</strong>
              </div>

              {item.field_coverage_percent >= 0 &&
                item.field_coverage_percent <= 100 && (
                <progress max={100} value={item.field_coverage_percent}
                  aria-label={item.class_label} />
              )}

              <small>
                Intersection: {formatAgriculture(item.intersection_area_m2)} m²
              </small>
            </div>
          ))}
        </div>
      )}

      <details>
        <summary>Observation quality and limitations</summary>

        <ul>
          {observation.quality_flags.map(flag => (
            <li key={flag}>{flag.replaceAll("_", " ")}</li>
          ))}

          {observation.limitations.map(note => (
            <li key={note}>{note}</li>
          ))}
        </ul>

        <p>{observation.attribution}</p>
      </details>
    </article>
  );
}

export function AgricultureIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: AgricultureTarget) {
  const target = useMemo(
    () => ({ farmId, fieldId, boundaryId, boundaryVersion }),
    [farmId, fieldId, boundaryId, boundaryVersion],
  );

  const [history, setHistory] = useState<AgricultureAcquisition[] | null>(null);
  const [selected, setSelected] = useState("");
  const [observations, setObservations] = useState<AgricultureObservation[] | null>(null);
  const [provenance, setProvenance] = useState<AgricultureProvenance | null>(null);
  const [provenanceError, setProvenanceError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [notice, setNotice] = useState("");
  const [crop, setCrop] = useState<CropCode>("CSV");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);

  const lock = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const rows = await getAgricultureHistory(
          target,
          offset,
          controller.signal,
        );

        if (controller.signal.aborted) return;

        if (!Array.isArray(rows) ||
          rows.some(item => !acquisitionMatches(item, target))) {
          throw new Error("Invalid acquisition identity.");
        }

        setHistory(rows);
        setSelected(rows[0]?.id ?? "");
        setNeedsRefresh(false);
        setHistoryError("");
      } catch {
        if (!controller.signal.aborted) {
          setHistoryError("Agricultural history could not be retrieved.");
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [target, revision, offset]);

  const current = history?.find(item => item.id === selected);

  useEffect(() => {
    if (!current) return;

    const acquisition = current;
    const controller = new AbortController();

    async function load() {
      try {
        const rows = await getAgricultureObservations(
          target,
          acquisition.id,
          controller.signal,
        );

        if (controller.signal.aborted) return;

        if (!Array.isArray(rows) ||
          rows.some(item => !observationMatches(item, acquisition))) {
          throw new Error("Invalid observation identity.");
        }

        setObservations(rows);
        setDetailError("");
      } catch {
        if (!controller.signal.aborted) {
          setDetailError("Agricultural observations could not be verified.");
        }

        return;
      }

      if (!acquisition.payload_sha256) return;

      try {
        const data = await getAgricultureProvenance(
          target,
          acquisition.id,
          controller.signal,
        );

        if (controller.signal.aborted) return;

        if (!provenanceMatches(data, acquisition)) {
          throw new Error("Provenance identity mismatch.");
        }

        setProvenance(data);
      } catch {
        if (!controller.signal.aborted) {
          setProvenanceError("Verified source provenance could not be retrieved.");
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [target, current, revision]);

  function clearDetail() {
    setObservations(null);
    setProvenance(null);
    setDetailError("");
    setProvenanceError("");
  }

  function refresh(nextOffset = 0) {
    clearDetail();
    setHistory(null);
    setHistoryError("");
    setSelected("");
    setConsent(false);
    setOffset(nextOffset);
    setRevision(value => value + 1);
  }

  async function acquire() {
    if (!consent || lock.current || !history || needsRefresh) return;

    lock.current = true;
    setBusy(true);
    setNotice("");
    setConsent(false);

    try {
      const result = await acquireAgriculture(target, crop, true);

      if (!mounted.current) return;

      if (!acquisitionMatches(result, target) ||
        result.crop_code !== crop) {
        throw new Error("Acquisition response mismatch.");
      }

      setNotice(
        `Acquisition recorded for ${result.crop_code}: ${result.status}.`,
      );

      refresh();
    } catch {
      if (mounted.current) {
        setNeedsRefresh(true);
        setNotice(
          "The acquisition result could not be confirmed. " +
          "Refresh history before retrying; a record may already exist.",
        );
      }
    } finally {
      lock.current = false;

      if (mounted.current) {
        setBusy(false);
      }
    }
  }

  return (
    <section className="gf-ag-panel">
      <header className="gf-ag-header">
        <div>
          <h3>Agricultural Intelligence</h3>
          <p>FAO / IIASA - GAEZ v5 regional crop suitability</p>
          <small>Boundary version {boundaryVersion}</small>
        </div>

        <button type="button" disabled={busy}
          onClick={() => refresh()}>
          Refresh history
        </button>
      </header>

      <div className="gf-ag-warning">
        Historical regional model estimates. These results are not
        crop recommendations, direct field measurements or yield predictions.
      </div>

      <section className="gf-ag-card">
        <h4>Acquire historical suitability evidence</h4>

        <div className="gf-ag-controls">
          <label>
            Crop code
            <select value={crop} disabled={busy}
              onChange={event => {
                setCrop(event.target.value as CropCode);
                setConsent(false);
              }}>
              {supportedCrops.map(code => (
                <option value={code} key={code}>{code}</option>
              ))}
            </select>
          </label>

          <div>
            <small>Historical reference period</small>
            <p>2001-2020</p>
          </div>

          <div>
            <small>Management scenario</small>
            <p>Rainfed, low input</p>
          </div>
        </div>

        <label className="gf-ag-consent">
          <input type="checkbox" checked={consent}
            disabled={busy || needsRefresh || !history}
            onChange={event => setConsent(event.target.checked)} />

          I consent to the selected field location being used
          for external provider raster requests.
        </label>

        <button className="gf-ag-primary" type="button"
          disabled={!consent || busy || needsRefresh || !history}
          onClick={() => void acquire()}>
          {busy ? "Acquiring evidence..." : "Acquire suitability evidence"}
        </button>

        <p className="gf-ag-muted">
          Only explicitly supported crop codes and the verified historical
          management scenario are enabled. New requests preserve history.
        </p>
      </section>

      {notice && <p className="gf-ag-warning" role="status">{notice}</p>}
      {historyError && <p role="alert">{historyError}</p>}

      {!history && !historyError && (
        <p role="status">Loading agricultural acquisition history...</p>
      )}

      {history && (
        <section className="gf-ag-card">
          <h4>Acquisition history</h4>

          {!history.length && (
            <p>No acquisitions found on this page.</p>
          )}

          {history.length > 0 && (
            <div className="gf-ag-table">
              <table>
                <thead>
                  <tr>
                    <th>Crop</th>
                    <th>Status</th>
                    <th>Reference period</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>
                  {history.map(item => (
                    <tr key={item.id}
                      className={selected === item.id ? "gf-ag-selected" : ""}>
                      <td><strong>{item.crop_code}</strong></td>
                      <td>{item.status}</td>
                      <td>{item.reference_period}</td>
                      <td>
                        <button type="button" disabled={busy}
                          aria-pressed={selected === item.id}
                          onClick={() => {
                            if (selected === item.id) return;
                            clearDetail();
                            setSelected(item.id);
                          }}>
                          {selected === item.id ? "Selected" : "View"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="gf-ag-row">
            <button type="button" disabled={offset === 0 || busy}
              onClick={() => refresh(Math.max(0, offset - agriculturePageSize))}>
              Previous
            </button>

            <small>Page {Math.floor(offset / agriculturePageSize) + 1}</small>

            <button type="button"
              disabled={history.length < agriculturePageSize || busy}
              onClick={() => refresh(offset + agriculturePageSize)}>
              Next
            </button>
          </div>
        </section>
      )}

      {current && (
        <>
          <div className="gf-ag-row">
            <div>
              <h4>Crop evidence - {current.crop_code}</h4>
              <p className="gf-ag-muted">
                {current.reference_period} - {managementLabel(current.management)}
                {" - "}{current.climate_model}
              </p>
            </div>

            <strong>{current.status}</strong>
          </div>

          {current.error_code && (
            <p role="status">Acquisition status: {current.error_code}</p>
          )}

          {detailError && <p role="alert">{detailError}</p>}

          {!observations && !detailError && (
            <p role="status">Loading agricultural observations...</p>
          )}

          {observations?.length === 0 && (
            <p>No publishable observations are available for this acquisition.</p>
          )}

          {observations?.map(item => (
            <ObservationCard key={item.id} observation={item} />
          ))}

          {provenanceError && (
            <p className="gf-ag-warning" role="alert">{provenanceError}</p>
          )}

          {provenance && (
            <details className="gf-ag-card">
              <summary>Verified dataset provenance</summary>

              <div className="gf-ag-details">
                <p>Source: {provenance.source_code}</p>
                <p>Provider: {provenance.provider}</p>
                <p>Dataset version: {provenance.dataset_version}</p>
                <p>Licence: {provenance.license_identifier}</p>
                <p>Native CRS: {provenance.native_crs}</p>
                <p>Area CRS: {provenance.area_crs}</p>
                <p>
                  Native resolution: {
                    formatAgriculture(provenance.resolution_degrees * 3600, 2)
                  } arc seconds
                </p>
                <p>Adapter: {provenance.adapter_version}</p>
                <p>Generation pinning: {
                  provenance.source_generation_pinned ? "Preserved" : "Not verified"
                }</p>
                <p>Full source checksum: {
                  provenance.full_source_checksum_verified
                    ? "Verified"
                    : "Not verified"
                }</p>
                <p>Manifest SHA-256: <code>{provenance.payload_sha256}</code></p>
              </div>

              {provenance.assets.map(asset => (
                <div className="gf-ag-source"
                  key={`${asset.indicator}-${asset.generation}`}>
                  <strong>{asset.indicator}</strong>
                  <p>{asset.object_name}</p>
                  <p>Generation: {asset.generation}</p>
                  <p>Provider CRC32C: {asset.provider_crc32c ?? "Unavailable"}</p>
                  <p>Size: {asset.size_bytes.toLocaleString()} bytes</p>
                </div>
              ))}

              <ul>
                {provenance.limitations.map(note => <li key={note}>{note}</li>)}
              </ul>

              <p>{provenance.attribution}</p>
            </details>
          )}
        </>
      )}
    </section>
  );
}
