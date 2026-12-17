import { SatelliteTimeSeriesPanel } from "./SatelliteTimeSeriesPanel";

import { SatelliteNDVIMap } from "./SatelliteNDVIMap";

import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  AlertCircle,
  Info,
  RefreshCw,
  Satellite,
} from "lucide-react";

import {
  acquireSatelliteData,
  getSatelliteAcquisitions,
  getSatelliteObservations,
} from "../../api/satellite";

import type {
  SatelliteAcquisition,
  SatelliteObservation,
} from "../../api/satellite";

import {
  describeSatelliteStatus,
  formatNDVI,
  formatPixelFraction,
  formatSatelliteTime,
  getUsableNDVISummary,
  ndviPosition,
  validateSatelliteDateRange,
} from "./satelliteDisplay";

import "../../styles/satellite-intelligence.css";


interface SatelliteIntelligencePanelProps {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}

type HistoryState =
  | {
      status: "loading";
    }
  | {
      status: "error";
    }
  | {
      status: "ready";
      items: SatelliteAcquisition[];
    };

type ObservationState =
  | {
      acquisitionId: string;
      status: "error";
    }
  | {
      acquisitionId: string;
      status: "ready";
      items: SatelliteObservation[];
    };

export function SatelliteIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: SatelliteIntelligencePanelProps) {
  const [history, setHistory] =
    useState<HistoryState>({
      status: "loading",
    });

  const [observations, setObservations] =
    useState<ObservationState | null>(null);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);

  const [startDate, setStartDate] =
    useState("");

  const [endDate, setEndDate] =
    useState("");

  const [consent, setConsent] =
    useState(false);

  const [busy, setBusy] =
    useState(false);

  const [message, setMessage] =
    useState<string | null>(null);

  const [retryBlocked, setRetryBlocked] =
    useState(false);

  const [revision, setRevision] =
    useState(0);

  const acquisitionRequest =
    useRef<AbortController | null>(null);

  const historyItems =
    history.status === "ready"
      ? history.items
      : [];

  const selected =
    historyItems.find(
      (item) => item.id === selectedId,
    ) ?? historyItems[0];

  const activeId = selected?.id;

  useEffect(() => {
    const controller = new AbortController();

    async function loadHistory() {
      try {
        const items =
          await getSatelliteAcquisitions(
            farmId,
            fieldId,
            boundaryVersion,
            controller.signal,
          );

        if (
          items.some(
            (item) =>
              item.field_boundary_id !== boundaryId,
          )
        ) {
          throw new Error(
            "Received mismatched field boundary.",
          );
        }

        if (!controller.signal.aborted) {
          setHistory({
            status: "ready",
            items,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setHistory({
            status: "error",
          });
        }
      }
    }

    void loadHistory();

    return () => controller.abort();
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    revision,
  ]);

  useEffect(() => {
    if (!activeId) {
      return;
    }

    const controller = new AbortController();

    async function loadObservations() {
      try {
        if (!activeId) {
          return;
        }

        const items =
          await getSatelliteObservations(
            farmId,
            fieldId,
            boundaryVersion,
            activeId,
            controller.signal,
          );

        if (!controller.signal.aborted) {
          setObservations({
            acquisitionId: activeId,
            status: "ready",
            items,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setObservations({
            acquisitionId: activeId,
            status: "error",
          });
        }
      }
    }

    void loadObservations();

    return () => controller.abort();
  }, [
    activeId,
    farmId,
    fieldId,
    boundaryVersion,
    revision,
  ]);

  useEffect(() => {
    return () => {
      acquisitionRequest.current?.abort();
    };
  }, []);

  function refreshHistory() {
    setMessage(null);

    setRetryBlocked(false);

    setHistory({
      status: "loading",
    });

    setObservations(null);

    setRevision(
      (current) => current + 1,
    );
  }

  const dateError =
    validateSatelliteDateRange(
      startDate,
      endDate,
    );

  async function handleAcquire() {
    if (
      !consent ||
      dateError ||
      busy ||
      retryBlocked ||
      history.status !== "ready" ||
      acquisitionRequest.current
    ) {
      return;
    }

    const controller = new AbortController();

    acquisitionRequest.current = controller;

    setBusy(true);

    setConsent(false);

    setMessage(null);

    try {
      const acquisition =
        await acquireSatelliteData(
          farmId,
          fieldId,
          boundaryVersion,
          {
            start_date: startDate,
            end_date: endDate,
            provider_coordinate_sharing_confirmed: true,
          },
          controller.signal,
        );

      if (controller.signal.aborted) {
        return;
      }

      if (
        acquisition.field_boundary_id !== boundaryId
      ) {
        throw new Error(
          "Satellite boundary mismatch.",
        );
      }

      setSelectedId(
        acquisition.id,
      );

      refreshHistory();

      if (acquisition.status === "failed") {
        setMessage(
          "Satellite acquisition failed. Review the acquisition history.",
        );
      }
    } catch {
      if (!controller.signal.aborted) {
        setRetryBlocked(true);

        setMessage(
          "The acquisition outcome is uncertain. " +
          "Refresh history before submitting another request.",
        );
      }
    } finally {
      if (
        acquisitionRequest.current === controller
      ) {
        acquisitionRequest.current = null;
      }

      if (!controller.signal.aborted) {
        setBusy(false);
      }
    }
  }

  const current =
    observations?.acquisitionId === activeId
      ? observations
      : null;

  const observation =
    current?.status === "ready"
      ? current.items.find(
          (item) =>
            item.variable_code_snapshot === "ndvi",
        )
      : undefined;

  const summary =
    selected?.status === "succeeded"
      ? getUsableNDVISummary(observation)
      : null;

  const coverage =
    observation?.valid_pixel_fraction;

  const coverageBar =
    typeof coverage === "number" &&
    Number.isFinite(coverage) &&
    coverage >= 0 &&
    coverage <= 1
      ? coverage * 100
      : 0;

  const metrics = [
    {
      label: "Mean NDVI",
      value: summary?.mean,
    },
    {
      label: "Median NDVI",
      value: summary?.median,
    },
    {
      label: "Minimum NDVI",
      value: summary?.minimum,
    },
    {
      label: "Maximum NDVI",
      value: summary?.maximum,
    },
  ];

  return (
    <section className="gf-satellite-panel">

      <header className="gf-satellite-header">

        <div className="gf-satellite-heading">

          <div className="gf-satellite-icon">
            <Satellite size={23} />
          </div>

          <div>
            <h2>Satellite Intelligence</h2>
            <p>
              Sentinel-2 Collection 1 · 10 m spectral resolution
            </p>
          </div>

        </div>

        <button
          type="button"
          className="gf-satellite-button"
          disabled={busy || history.status === "loading"}
          onClick={refreshHistory}
        >
          <RefreshCw size={16} />
          Refresh history
        </button>

      </header>

      <div className="gf-satellite-controls">

        <label>
          Start date (UTC)
          <input
            type="date"
            value={startDate}
            disabled={busy}
            onChange={(event) => {
              setStartDate(event.target.value);
              setConsent(false);
            }}
          />
        </label>

        <label>
          End date (UTC)
          <input
            type="date"
            value={endDate}
            disabled={busy}
            min={startDate || undefined}
            onChange={(event) => {
              setEndDate(event.target.value);
              setConsent(false);
            }}
          />
        </label>

        <label>
          Acquisition history

          <select
            value={activeId ?? ""}
            disabled={busy || historyItems.length === 0}
            onChange={(event) =>
              setSelectedId(event.target.value)
            }
          >
            {historyItems.length === 0 && (
              <option value="">
                No stored acquisitions
              </option>
            )}

            {historyItems.map((item) => (
              <option
                key={item.id}
                value={item.id}
              >
                {formatSatelliteTime(item.finished_at)}
                {" — "}
                {describeSatelliteStatus(item.status)}
              </option>
            ))}
          </select>

        </label>

      </div>

      {startDate && endDate && dateError && (
        <p role="alert">
          {dateError}
        </p>
      )}

      <div className="gf-satellite-consent">

        <label>
          <input
            type="checkbox"
            checked={consent}
            disabled={busy}
            onChange={(event) =>
              setConsent(event.target.checked)
            }
          />

          I agree to share this field's geographical
          boundary with the satellite data provider
          for this acquisition.
        </label>

        <button
          type="button"
          className="gf-satellite-button gf-satellite-primary"
          disabled={
            busy ||
            !consent ||
            Boolean(dateError) ||
            retryBlocked ||
            history.status !== "ready"
          }
          onClick={() => void handleAcquire()}
        >
          {busy
            ? "Retrieving satellite imagery..."
            : "Acquire satellite data"}
        </button>

      </div>

      {busy && (
        <p role="status">
          Retrieving satellite raster windows.
          This can take several minutes.
          Do not repeat the request.
        </p>
      )}

      {message && (
        <div
          className="gf-satellite-warning"
          role="alert"
        >
          <AlertCircle size={18} />
          <span>{message}</span>
        </div>
      )}

      {history.status === "loading" && (
        <p role="status">
          Loading satellite acquisition history...
        </p>
      )}

      {history.status === "error" && (
        <p role="alert">
          Unable to load satellite acquisition history.
          Select Refresh history to retry.
        </p>
      )}

      {history.status === "ready" &&
        historyItems.length === 0 && (
          <p>
            No satellite data has been acquired
            for this field boundary.
          </p>
        )}

      {selected && (
        <div className="gf-satellite-status">

          <span>
            {describeSatelliteStatus(selected.status)}
          </span>

          <span>
            Boundary version {boundaryVersion}
          </span>

        </div>
      )}

      {selected && !current && (
        <p role="status">
          Loading NDVI observations...
        </p>
      )}

      {current?.status === "error" && (
        <p role="alert">
          Unable to load satellite observations.
        </p>
      )}

      {selected &&
        current?.status === "ready" &&
        !summary && (
          <div className="gf-satellite-warning">

            <AlertCircle size={20} />

            <div>

              <strong>No usable NDVI statistics</strong>

              <p>
                {observation?.missing_reason ||
                  "No publishable NDVI result passed the quality checks."}
              </p>

            </div>

          </div>
        )}

      {summary && (
        <div className="gf-satellite-observation-date">
          Satellite observation:
          {" "}
          {formatSatelliteTime(observation?.acquisition_time)}
        </div>
      )}

      <div className="gf-satellite-grid">

        {metrics.map((metric) => (
          <article
            className="gf-satellite-metric"
            key={metric.label}
          >
            <span>{metric.label}</span>

            <strong>
              {formatNDVI(metric.value)}
            </strong>

            <small>
              {summary
                ? "Satellite-derived indicator"
                : "No publishable value"}
            </small>
          </article>
        ))}

      </div>

      {observation && (
        <article className="gf-satellite-card">

          <h3>Spatial quality and coverage</h3>

          <div className="gf-satellite-coverage-heading">

            <span>Valid selected pixels</span>

            <strong>
              {formatPixelFraction(coverage)}
            </strong>

          </div>

          {typeof coverage === "number" &&
            Number.isFinite(coverage) &&
            coverage >= 0 &&
            coverage <= 1 && (
              <div
                className="gf-satellite-coverage-bar"
                role="progressbar"
                aria-label="Valid selected satellite pixels"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={coverageBar}
              >
                <div
                  style={{
                    width: `${coverageBar}%`,
                  }}
                />
              </div>
            )}

          <div className="gf-satellite-detail-grid">

            <div>
              <span>Selected pixel centres</span>
              <strong>
                {observation.selected_pixel_count?.toLocaleString("en-IN") ??
                  "Unavailable"}
              </strong>
            </div>

            <div>
              <span>Valid NDVI pixels</span>
              <strong>
                {observation.valid_pixel_count?.toLocaleString("en-IN") ??
                  "Unavailable"}
              </strong>
            </div>

            <div>
              <span>Excluded pixels</span>
              <strong>
                {observation.excluded_pixel_count?.toLocaleString("en-IN") ??
                  "Unavailable"}
              </strong>
            </div>

            <div>
              <span>Reflectance resolution</span>
              <strong>
                {observation.spatial_resolution_m ?? "—"} m
              </strong>
            </div>

            <div>
              <span>Classification resolution</span>
              <strong>
                {observation.classification_resolution_m ?? "—"} m
              </strong>
            </div>

            <div>
              <span>Scene-wide cloud cover</span>
              <strong>
                {typeof observation.scene_cloud_cover === "number" &&
                Number.isFinite(observation.scene_cloud_cover)
                  ? `${observation.scene_cloud_cover.toFixed(2)}%`
                  : "Unavailable"}
              </strong>
            </div>

          </div>

          <p>
            Valid pixel coverage describes selected raster
            centres rather than the percentage of total
            geographical field area.
          </p>

          <details>
            <summary>Processing quality flags</summary>

            <ul>
              {observation.quality_flags.map((flag) => (
                <li key={flag}>{flag}</li>
              ))}
            </ul>
          </details>

        </article>
      )}

      <article className="gf-satellite-card">

        <h3>NDVI statistical distribution</h3>

        {summary ? (
          <>

            <div
              className="gf-satellite-distribution"
              role="img"
              aria-label={
                `NDVI minimum ${summary.minimum}, ` +
                `10th percentile ${summary.p10}, ` +
                `median ${summary.median}, ` +
                `90th percentile ${summary.p90}, ` +
                `maximum ${summary.maximum}, ` +
                `mean ${summary.mean}`
              }
            >

              <div className="gf-satellite-distribution-track">

                <div
                  className="gf-satellite-minmax"
                  style={{
                    left: `${ndviPosition(summary.minimum)}%`,
                    width: `${
                      ndviPosition(summary.maximum) -
                      ndviPosition(summary.minimum)
                    }%`,
                  }}
                />

                <div
                  className="gf-satellite-quantiles"
                  style={{
                    left: `${ndviPosition(summary.p10)}%`,
                    width: `${
                      ndviPosition(summary.p90) -
                      ndviPosition(summary.p10)
                    }%`,
                  }}
                />

                <div
                  className="gf-satellite-median-marker"
                  style={{
                    left: `${ndviPosition(summary.median)}%`,
                  }}
                />

                <div
                  className="gf-satellite-mean-marker"
                  style={{
                    left: `${ndviPosition(summary.mean)}%`,
                  }}
                />

              </div>

              <div className="gf-satellite-scale">
                <span>-1</span>
                <span>-0.5</span>
                <span>0</span>
                <span>0.5</span>
                <span>1</span>
              </div>

            </div>

            <div className="gf-satellite-legend">
              <span>Minimum–maximum</span>
              <span>10th–90th percentile</span>
              <span>Median and mean markers</span>
            </div>

            <div className="gf-satellite-detail-grid">

              <div>
                <span>10th percentile</span>
                <strong>{formatNDVI(summary.p10)}</strong>
              </div>

              <div>
                <span>90th percentile</span>
                <strong>{formatNDVI(summary.p90)}</strong>
              </div>

              <div>
                <span>Standard deviation</span>
                <strong>
                  {summary.standard_deviation.toFixed(4)}
                </strong>
              </div>

            </div>

            <p>
              These percentiles describe variability among
              valid NDVI pixels, not model prediction
              uncertainty or a histogram.
            </p>

          </>
        ) : (
          <p>
            NDVI statistics are unavailable.
          </p>
        )}

      </article>

      {summary &&
        observation?.ndvi_map_available &&
        selected && (
          <SatelliteNDVIMap
            key={`${boundaryId}-${boundaryVersion}-${selected.id}`}
            farmId={farmId}
            fieldId={fieldId}
            boundaryId={boundaryId}
            boundaryVersion={boundaryVersion}
            acquisitionId={selected.id}
            manifestSha256={selected.payload_sha256}
          />
        )}

      {observation?.search_truncated && (
        <div className="gf-satellite-warning">

          <AlertCircle size={18} />

          <span>
            The scene search was truncated. The selected
            scene was chosen from the returned results,
            not necessarily from every available scene.
          </span>

        </div>
      )}

      <SatelliteTimeSeriesPanel
        key={`${boundaryId}-${boundaryVersion}-history`}
        farmId={farmId}
        fieldId={fieldId}
        boundaryId={boundaryId}
        boundaryVersion={boundaryVersion}
        refreshRevision={revision}
        availableAcquisitionIds={historyItems.map(
          (item) => item.id
        )}
        selectedAcquisitionId={activeId}
        onSelectAcquisition={setSelectedId}
      />

      <article className="gf-satellite-card">

        <h3>Source and limitations</h3>

        <p>
          <Info size={16} />
          {" "}
          NDVI is a satellite-derived vegetation indicator.
          It is not a direct measurement of crop yield,
          disease, soil fertility or irrigation demand.
        </p>

        <p>
          Historical imagery describes conditions on its
          satellite acquisition date, not current field
          conditions.
        </p>

        <p>
          Source: Copernicus / ESA, accessed through
          Element 84 Earth Search.
        </p>

        {observation?.attribution && (
          <p>{observation.attribution}</p>
        )}

        {selected && (
          <details>

            <summary>Acquisition provenance</summary>

            <dl className="gf-satellite-provenance">

              <dt>Acquisition ID</dt>
              <dd>{selected.id}</dd>

              <dt>Provider</dt>
              <dd>{selected.provider_snapshot}</dd>

              <dt>Dataset version</dt>
              <dd>{selected.dataset_version_snapshot ?? "Unavailable"}</dd>

              <dt>Satellite scene</dt>
              <dd>{observation?.scene_id ?? "Unavailable"}</dd>

              <dt>Requested dates</dt>
              <dd>
                {selected.start_date ?? "—"}
                {" to "}
                {selected.end_date ?? "—"}
              </dd>

              <dt>Acquisition completed</dt>
              <dd>
                {formatSatelliteTime(selected.finished_at)}
              </dd>

              <dt>Processing version</dt>
              <dd>
                {observation?.processing_version ?? "Unavailable"}
              </dd>

              <dt>Adapter version</dt>
              <dd>
                {observation?.adapter_version ?? "Unavailable"}
              </dd>

              <dt>Licence</dt>
              <dd>
                {selected.license_identifier_snapshot ?? "Unavailable"}
              </dd>

              <dt>Payload SHA-256</dt>
              <dd>
                {selected.payload_sha256 ?? "Unavailable"}
              </dd>

            </dl>

          </details>
        )}

      </article>

    </section>
  );
}
