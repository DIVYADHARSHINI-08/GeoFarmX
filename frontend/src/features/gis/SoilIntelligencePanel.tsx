import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  Layers,
  RefreshCw,
  Info,
  AlertCircle,
} from "lucide-react";

import {
  SOIL_DEPTHS,
  acquireSoil,
  getSoilAcquisitions,
  getSoilObservations,
} from "../../api/soil";

import type {
  SoilAcquisition,
  SoilDepth,
  SoilObservation,
  SoilTarget,
} from "../../api/soil";

import {
  SOIL_PROPERTIES,
  describeSoilStatus,
  formatSoilValue,
  getTextureComposition,
  isSuspiciousZeroBatch,
  predictionInterval,
} from "./soilDisplay";

import "../../styles/soil-intelligence.css";

type HistoryState = {
  status: "loading" | "ready" | "error";
  items: SoilAcquisition[];
};

type ObservationState = {
  id: string;
  status: "ready" | "error";
  items: SoilObservation[];
};

export function SoilIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: SoilTarget) {
  const target = useMemo(
    () => ({
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    }),
    [farmId, fieldId, boundaryId, boundaryVersion],
  );

  const [depth, setDepth] = useState<SoilDepth>("0-5cm");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const [selectedId, setSelectedId] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  const [history, setHistory] = useState<HistoryState>({
    status: "loading",
    items: [],
  });

  const [observations, setObservations] =
    useState<ObservationState | null>(null);

  const pendingRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    void getSoilAcquisitions(target, controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) {
          setHistory({ status: "ready", items });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHistory({ status: "error", items: [] });
        }
      });

    return () => controller.abort();
  }, [target, version]);

  useEffect(() => {
    return () => {
      pendingRequest.current?.abort();
    };
  }, [target]);

  const depthHistory = history.items.filter(
    (item) => item.depth === depth,
  );

  const selected =
    depthHistory.find((item) => item.id === selectedId) ??
    depthHistory[0];

  const acquisitionId = selected?.id;

  useEffect(() => {
    if (!acquisitionId) return;

    const controller = new AbortController();

    void getSoilObservations(
      target,
      acquisitionId,
      controller.signal,
    )
      .then((items) => {
        if (!controller.signal.aborted) {
          setObservations({
            id: acquisitionId,
            status: "ready",
            items,
          });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setObservations({
            id: acquisitionId,
            status: "error",
            items: [],
          });
        }
      });

    return () => controller.abort();
  }, [target, acquisitionId, version]);

  const current =
    observations?.id === acquisitionId
      ? observations
      : null;

  const values = current?.items ?? [];

  const withheld =
    selected?.status === "no_data" ||
    selected?.status === "failed" ||
    isSuspiciousZeroBatch(values);

  const texture = withheld
    ? null
    : getTextureComposition(values);

  const loadingObservations =
    Boolean(acquisitionId) && current === null;

  function refreshHistory() {
    setMessage(null);
    setHistory({ status: "loading", items: [] });
    setObservations(null);
    setVersion((value) => value + 1);
  }

  async function handleAcquire() {
    if (!consent || busy || pendingRequest.current) return;

    const controller = new AbortController();

    pendingRequest.current = controller;

    setBusy(true);
    setConsent(false);
    setMessage(null);

    try {
      const result = await acquireSoil(
        target,
        depth,
        true,
        controller.signal,
      );

      if (controller.signal.aborted) return;

      setHistory((previous) => ({
        status: "ready",
        items: [
          result,
          ...previous.items.filter(
            (item) => item.id !== result.id,
          ),
        ],
      }));

      setSelectedId(result.id);
    } catch {
      if (!controller.signal.aborted) {
        setMessage(
          "Unable to confirm acquisition completion. " +
          "Refresh history before requesting another acquisition.",
        );
      }
    } finally {
      if (pendingRequest.current === controller) {
        pendingRequest.current = null;
      }

      if (!controller.signal.aborted) {
        setBusy(false);
      }
    }
  }

  return (
    <section className="gf-soil-panel" aria-label="Soil intelligence">
      <header className="gf-soil-header">
        <div className="gf-soil-heading">
          <div className="gf-soil-icon">
            <Layers size={22} />
          </div>
          <div>
            <h2>Soil Intelligence</h2>
            <p>ISRIC SoilGrids · 250 m grid estimates</p>
          </div>
        </div>

        <button
          type="button"
          className="gf-soil-button"
          onClick={refreshHistory}
          disabled={busy || history.status === "loading"}
        >
          <RefreshCw size={15} />
          Refresh history
        </button>
      </header>

      <div className="gf-soil-controls">
        <label>
          Soil depth
          <select
            value={depth}
            disabled={busy}
            onChange={(event) => {
              setDepth(event.target.value as SoilDepth);
              setSelectedId("");
              setConsent(false);
              setMessage(null);
            }}
          >
            {SOIL_DEPTHS.map((item) => (
              <option key={item} value={item}>
                {item.replace("-", " – ").replace("cm", " cm")}
              </option>
            ))}
          </select>
        </label>

        <label>
          Acquisition history
          <select
            value={acquisitionId ?? ""}
            disabled={busy || !depthHistory.length}
            onChange={(event) => setSelectedId(event.target.value)}
          >
            {!depthHistory.length && (
              <option value="">No acquisitions</option>
            )}

            {depthHistory.map((item) => (
              <option key={item.id} value={item.id}>
                {item.finished_at
                  ? new Date(item.finished_at).toLocaleString()
                  : "Pending"}
                {" — "}
                {describeSoilStatus(item.status)}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="gf-soil-consent">
        <label>
          <input
            type="checkbox"
            checked={consent}
            disabled={busy}
            onChange={(event) => setConsent(event.target.checked)}
          />
          I agree to share this field's representative coordinates
          with ISRIC for this soil acquisition.
        </label>

        <button
          type="button"
          className="gf-soil-button gf-soil-primary"
          disabled={
            !consent ||
            busy ||
            history.status !== "ready" ||
            message !== null
          }
          onClick={() => void handleAcquire()}
        >
          {busy ? "Retrieving soil predictions…" : "Acquire soil data"}
        </button>
      </div>

      {busy && (
        <p role="status">
          Retrieving 21 raster datasets. This may take several minutes.
          Do not repeat the request while it is running.
        </p>
      )}

      {message && (
        <div className="gf-soil-warning" role="alert">
          <AlertCircle size={18} />
          <span>{message}</span>
        </div>
      )}

      {history.status === "loading" && (
        <p role="status">Loading acquisition history…</p>
      )}

      {history.status === "error" && (
        <p role="alert">Unable to load soil acquisition history.</p>
      )}

      {selected && (
        <div className="gf-soil-status">
          <span>{describeSoilStatus(selected.status)}</span>
          <span>Boundary version {boundaryVersion}</span>
        </div>
      )}

      {withheld && (
        <div className="gf-soil-warning">
          <AlertCircle size={20} />
          <div>
            <strong>No usable soil predictions</strong>
            <p>
              This acquisition contains unavailable or untrusted
              predictions. Original source data is retained.
              Do not use these estimates for agricultural decisions.
            </p>
          </div>
        </div>
      )}

      {loadingObservations && (
        <p role="status">Loading soil observations…</p>
      )}

      {current?.status === "error" && (
        <p role="alert">Unable to load soil observations.</p>
      )}

      <div className="gf-soil-grid">
        {SOIL_PROPERTIES.map(({ code, name }) => {
          const observation = values.find(
            (item) => item.variable_code_snapshot === code,
          );

          const interval = predictionInterval(
            observation,
            withheld,
          );

          return (
            <article className="gf-soil-metric" key={code}>
              <span>{name}</span>

              <strong>
                {formatSoilValue(observation, withheld)}
              </strong>

              {observation && !withheld && (
                <small>
                  {observation.primary_statistic === "mean"
                    ? "Mean prediction"
                    : "Median prediction"}
                  {" · "}
                  {observation.quality_status}
                </small>
              )}

              {interval && (
                <small>
                  5th–95th prediction quantiles: {interval}
                </small>
              )}

              {observation?.missing_reason && (
                <small>{observation.missing_reason}</small>
              )}
            </article>
          );
        })}
      </div>

      <article className="gf-soil-card">
        <h3>Soil texture composition</h3>

        {texture ? (
          <>
            <div
              className="gf-soil-texture"
              aria-label="Relative soil texture composition"
            >
              {texture.entries.map((entry) => (
                <div
                  key={entry.code}
                  className={`gf-soil-texture-${entry.code}`}
                  style={{ flexGrow: entry.value }}
                  title={`${entry.code}: ${entry.value}%`}
                />
              ))}
            </div>

            <div className="gf-soil-legend">
              {texture.entries.map((entry) => (
                <span key={entry.code}>
                  {entry.code}: {entry.value.toFixed(1)}%
                </span>
              ))}
            </div>

            <p>
              Source total: {texture.total.toFixed(1)}%.
              The bar shows relative proportions; original
              predictions are not normalized or changed.
            </p>
          </>
        ) : (
          <p>
            Texture composition is unavailable or has not
            passed the consistency check.
          </p>
        )}
      </article>

      <article className="gf-soil-card">
        <h3>Source and limitations</h3>

        <p>
          <Info size={16} />
          SoilGrids predictions represent a grid cell at the
          field's representative point, not a laboratory
          measurement or whole-field average.
        </p>

        <p>
          Total nitrogen is not equivalent to plant-available
          nitrogen. Prediction quantiles express model uncertainty.
        </p>

        <p>
          Source: ISRIC World Soil Information — SoilGrids.
          Licence: CC BY 4.0.
          {" "}
          <a
            href="https://soilgrids.org/"
            target="_blank"
            rel="noreferrer"
          >
            View source
          </a>
        </p>

        {selected?.payload_sha256 && (
          <details>
            <summary>Acquisition provenance</summary>
            <p>Acquisition ID: {selected.id}</p>
            <p>Payload SHA256: {selected.payload_sha256}</p>
            <p>Depth: {selected.depth}</p>
          </details>
        )}
      </article>
    </section>
  );
}
