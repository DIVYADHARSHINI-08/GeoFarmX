import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  Mountain,
  RefreshCw,
  AlertTriangle,
  Info,
} from "lucide-react";

import {
  acquireTerrain,
  getTerrainObservations,
  listTerrainAcquisitions,
} from "../../api/terrain";

import type {
  TerrainTarget,
  TerrainAcquisition,
  TerrainObservation,
} from "../../api/terrain";

import {
  usableTerrainValue,
  formatTerrainNumber,
  compassDirection,
  formatCoverage,
  terrainStatusLabel,
  terrainMissingMessage,
  aspectConcentration,
} from "./terrainDisplay";

import "../../styles/terrain-intelligence.css";

interface TerrainSnapshot {
  history: TerrainAcquisition[];
  acquisition: TerrainAcquisition | null;
  observations: TerrainObservation[];
}

async function readSnapshot(
  target: TerrainTarget,
  acquisitionId: string | null,
  signal: AbortSignal,
): Promise<TerrainSnapshot> {
  const history = await listTerrainAcquisitions(
    target,
    signal,
  );

  if (
    history.some(
      (item) =>
        item.field_boundary_id !== target.boundaryId,
    )
  ) {
    throw new Error(
      "Terrain acquisition boundary mismatch.",
    );
  }

  const ordered = [...history].sort(
    (a, b) =>
      (b.started_at ?? "").localeCompare(
        a.started_at ?? "",
      ),
  );

  const acquisition = acquisitionId
    ? ordered.find(
        (item) => item.id === acquisitionId,
      ) ?? null
    : ordered[0] ?? null;

  if (acquisitionId && !acquisition) {
    throw new Error("Acquisition not available.");
  }

  const observations = acquisition
    ? await getTerrainObservations(
        target,
        acquisition.id,
        signal,
      )
    : [];

  return {
    history: ordered,
    acquisition,
    observations,
  };
}

function formatDate(value: string | null): string {
  if (!value) {
    return "Not available";
  }

  const date = new Date(value);

  return Number.isFinite(date.getTime())
    ? date.toLocaleString("en-IN")
    : "Not available";
}

function TerrainMetric({
  label,
  observation,
  acquisitionUsable,
}: {
  label: string;
  observation?: TerrainObservation;
  acquisitionUsable: boolean;
}) {
  const value = acquisitionUsable
    ? usableTerrainValue(observation)
    : null;

  const unit = observation?.unit === "deg"
    ? "\u00b0"
    : observation?.unit ?? "";

  const direction =
    observation?.variable_code_snapshot === "aspect"
      ? compassDirection(value)
      : null;

  return (
    <article className="gf-terrain-metric">
      <span>{label}</span>

      <strong>
        {formatTerrainNumber(value, unit)}
      </strong>

      {direction && (
        <span className="gf-terrain-direction">
          {direction}
        </span>
      )}

      {value === null ? (
        <p>
          {observation?.missing_reason ??
            "No usable terrain estimate."}
        </p>
      ) : (
        <>
          <p>
            Valid selected pixels:{" "}
            {formatCoverage(
              observation?.valid_pixel_fraction,
            )}
          </p>

          <p>
            Quality: {observation?.quality_status}
          </p>
        </>
      )}
    </article>
  );
}

function MetricStatistics({
  title,
  observation,
  acquisitionUsable,
}: {
  title: string;
  observation?: TerrainObservation;
  acquisitionUsable: boolean;
}) {
  if (
    !acquisitionUsable ||
    usableTerrainValue(observation) === null
  ) {
    return (
      <section className="gf-terrain-section">
        <h4>{title}</h4>
        <p>Statistics unavailable.</p>
      </section>
    );
  }

  const statistics = [
    ["Minimum", "minimum"],
    ["Maximum", "maximum"],
    ["Mean", "mean"],
    ["Median", "median"],
    ["Range", "range"],
    ["Standard deviation", "standard_deviation"],
  ];

  const unit = observation?.unit === "deg"
    ? "\u00b0"
    : observation?.unit ?? "";

  return (
    <section className="gf-terrain-section">
      <h4>{title}</h4>

      <dl className="gf-terrain-statistics">
        {statistics.map(([label, key]) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd>
              {formatTerrainNumber(
                observation?.summary?.[key],
                unit,
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function TerrainIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: TerrainTarget) {
  const target = useMemo(
    () => ({
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    }),
    [
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    ],
  );

  const [snapshot, setSnapshot] =
    useState<TerrainSnapshot>({
      history: [],
      acquisition: null,
      observations: [],
    });

  const [busy, setBusy] = useState(true);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(
    null,
  );

  const controller = useRef<AbortController | null>(
    null,
  );

  useEffect(() => {
    const request = new AbortController();

    controller.current = request;

    void readSnapshot(
      target,
      null,
      request.signal,
    )
      .then((result) => {
        if (!request.signal.aborted) {
          setSnapshot(result);
          setError(null);
        }
      })
      .catch(() => {
        if (!request.signal.aborted) {
          setError("Unable to load terrain history.");
        }
      })
      .finally(() => {
        if (!request.signal.aborted) {
          setBusy(false);
        }
      });

    return () => {
      controller.current?.abort();
    };
  }, [target]);

  async function execute(
    operation: (
      signal: AbortSignal,
    ) => Promise<TerrainSnapshot>,
    failureMessage: string,
  ) {
    controller.current?.abort();

    const request = new AbortController();

    controller.current = request;

    setBusy(true);
    setError(null);

    try {
      const result = await operation(
        request.signal,
      );

      if (!request.signal.aborted) {
        setSnapshot(result);
      }
    } catch {
      if (!request.signal.aborted) {
        setError(failureMessage);
      }
    } finally {
      if (!request.signal.aborted) {
        setBusy(false);
      }
    }
  }

  function refreshHistory(
    acquisitionId: string | null = null,
  ) {
    void execute(
      (signal) =>
        readSnapshot(
          target,
          acquisitionId,
          signal,
        ),
      "Unable to retrieve terrain records.",
    );
  }

  function requestTerrain() {
    if (!consent || busy) {
      return;
    }

    setConsent(false);

    void execute(
      async (signal) => {
        const acquisition = await acquireTerrain(
          target,
          true,
          signal,
        );

        if (
          acquisition.field_boundary_id !== boundaryId
        ) {
          throw new Error("Boundary mismatch.");
        }

        return readSnapshot(
          target,
          acquisition.id,
          signal,
        );
      },
      "Terrain request did not finish successfully. " +
      "Refresh history before trying again; the " +
      "server may already have recorded an acquisition.",
    );
  }

  const {
    history,
    acquisition,
    observations,
  } = snapshot;

  const elevation = observations.find(
    (item) =>
      item.variable_code_snapshot === "elevation",
  );

  const slope = observations.find(
    (item) =>
      item.variable_code_snapshot === "slope",
  );

  const aspect = observations.find(
    (item) =>
      item.variable_code_snapshot === "aspect",
  );

  const acquisitionUsable =
    acquisition?.status === "succeeded";

  const flags = [
    ...new Set(
      observations.flatMap(
        (item) => item.quality_flags ?? [],
      ),
    ),
  ];

  return (
    <section
      className="gf-terrain-panel"
      aria-label="Terrain Intelligence"
      aria-busy={busy}
    >
      <header className="gf-terrain-header">
        <div className="gf-terrain-heading">
          <div className="gf-terrain-icon">
            <Mountain size={22} />
          </div>

          <div>
            <h3>Terrain Intelligence</h3>
            <p>Copernicus DEM - nominal 30 m grid</p>
          </div>
        </div>

        <button
          type="button"
          className="gf-terrain-button"
          disabled={busy}
          onClick={() => refreshHistory()}
        >
          <RefreshCw size={15} />
          Refresh history
        </button>
      </header>

      <div className="gf-terrain-controls">
        <label className="gf-terrain-history">
          Acquisition history

          <select
            disabled={busy || history.length === 0}
            value={acquisition?.id ?? ""}
            onChange={(event) =>
              refreshHistory(event.target.value)
            }
          >
            {history.length === 0 && (
              <option value="">
                No previous acquisitions
              </option>
            )}

            {history.map((item) => (
              <option key={item.id} value={item.id}>
                {formatDate(item.started_at)}
                {" - "}
                {terrainStatusLabel(item.status)}
              </option>
            ))}
          </select>
        </label>

        <div className="gf-terrain-acquire">
          <label className="gf-terrain-consent">
            <input
              type="checkbox"
              checked={consent}
              disabled={busy}
              onChange={(event) =>
                setConsent(event.target.checked)
              }
            />

            <span>
              I agree to permit field location-based
              DEM tile retrieval from the provider.
            </span>
          </label>

          <button
            type="button"
            className="gf-terrain-button gf-terrain-primary"
            disabled={busy || !consent}
            onClick={requestTerrain}
          >
            Acquire terrain data
          </button>
        </div>
      </div>

      {busy && (
        <div className="gf-terrain-section" role="status">
          Loading terrain records or processing DEM
          tiles. New acquisitions may take several
          minutes.
        </div>
      )}

      {error && (
        <div className="gf-terrain-warning" role="alert">
          <AlertTriangle size={19} />
          <p>{error}</p>
        </div>
      )}

      {!busy && !error && !acquisition && (
        <div className="gf-terrain-section">
          No terrain acquisition exists for this
          boundary version.
        </div>
      )}

      {!busy && !error && acquisition && (
        <>
          <div className="gf-terrain-status">
            <strong>
              {terrainStatusLabel(acquisition.status)}
            </strong>

            <span>
              Boundary version {boundaryVersion}
            </span>
          </div>

          {acquisition.status === "no_data" && (
            <div className="gf-terrain-warning">
              <AlertTriangle size={20} />

              <div>
                <strong>
                  No usable terrain predictions
                </strong>

                <p>
                  {terrainMissingMessage(observations)}
                </p>
              </div>
            </div>
          )}

          {acquisition.status === "failed" && (
            <div className="gf-terrain-warning">
              <AlertTriangle size={20} />

              <div>
                <strong>Terrain acquisition failed</strong>
                <p>
                  Error:{" "}
                  {acquisition.error_code ??
                    "Not provided"}
                </p>
              </div>
            </div>
          )}

          <div className="gf-terrain-metric-grid">
            <TerrainMetric
              label="Mean elevation"
              observation={elevation}
              acquisitionUsable={acquisitionUsable}
            />

            <TerrainMetric
              label="Mean slope"
              observation={slope}
              acquisitionUsable={acquisitionUsable}
            />

            <TerrainMetric
              label="Mean aspect"
              observation={aspect}
              acquisitionUsable={acquisitionUsable}
            />
          </div>

          <div className="gf-terrain-detail-grid">
            <MetricStatistics
              title="Elevation statistics"
              observation={elevation}
              acquisitionUsable={acquisitionUsable}
            />

            <MetricStatistics
              title="Slope statistics"
              observation={slope}
              acquisitionUsable={acquisitionUsable}
            />
          </div>

          <section className="gf-terrain-section">
            <h4>Aspect and directional variation</h4>

            <p>
              {acquisitionUsable
                ? aspectConcentration(aspect)
                : "Aspect statistics unavailable."}
            </p>

            <p>
              Aspect describes downhill orientation,
              not measured drainage or water flow.
            </p>
          </section>

          <section className="gf-terrain-section">
            <h4>Spatial quality and coverage</h4>

            <dl className="gf-terrain-statistics">
              <div>
                <dt>Selected pixel centres</dt>
                <dd>
                  {formatTerrainNumber(
                    elevation?.selected_pixel_count,
                  )}
                </dd>
              </div>

              <div>
                <dt>Nominal spatial resolution</dt>
                <dd>
                  {formatTerrainNumber(
                    elevation?.spatial_resolution_m,
                    "m",
                  )}
                </dd>
              </div>

              <div>
                <dt>Valid elevation fraction</dt>
                <dd>
                  {formatCoverage(
                    elevation?.valid_pixel_fraction,
                  )}
                </dd>
              </div>

              <div>
                <dt>Valid slope fraction</dt>
                <dd>
                  {formatCoverage(
                    slope?.valid_pixel_fraction,
                  )}
                </dd>
              </div>

              <div>
                <dt>Valid aspect fraction</dt>
                <dd>
                  {formatCoverage(
                    aspect?.valid_pixel_fraction,
                  )}
                </dd>
              </div>

              <div>
                <dt>Vertical reference</dt>
                <dd>
                  {elevation?.vertical_reference ??
                    "Unavailable"}
                </dd>
              </div>
            </dl>

            <p>
              Valid pixel fractions describe selected
              raster centres, not percentage of total
              field area covered.
            </p>

            <details className="gf-terrain-details">
              <summary>Processing quality flags</summary>

              {flags.length > 0 ? (
                <ul>
                  {flags.map((flag) => (
                    <li key={flag}>
                      {flag.replaceAll("_", " ")}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No quality flags reported.</p>
              )}
            </details>
          </section>

          <section className="gf-terrain-section">
            <h4>Source and limitations</h4>

            <p className="gf-terrain-note">
              <Info size={17} />

              <span>
                Terrain indicators are derived from
                a historical digital surface model.
                Vegetation and buildings can affect
                elevation estimates. This is not a
                certified topographic survey.
              </span>
            </p>

            <p>
              Small fields may contain no native grid
              pixel centres. No interpolation or
              fabricated replacement measurement is
              applied.
            </p>

            <p>
              Produced using Copernicus WorldDEM-30.
            </p>

            <p>
              {acquisition.attribution_snapshot
                ?.replaceAll("\u00c2\u00a9", "\u00a9")
                ?? "Source attribution unavailable."}
            </p>

            <details className="gf-terrain-details">
              <summary>Acquisition provenance</summary>

              <dl className="gf-terrain-provenance">
                <dt>Provider</dt>
                <dd>{acquisition.provider_snapshot}</dd>

                <dt>Source</dt>
                <dd>{acquisition.source_code_snapshot}</dd>

                <dt>Dataset version</dt>
                <dd>
                  {acquisition.dataset_version_snapshot ??
                    "Not recorded"}
                </dd>

                <dt>Licence identifier</dt>
                <dd>
                  {acquisition.license_identifier_snapshot ??
                    "Not recorded"}
                </dd>

                <dt>Processing version</dt>
                <dd>
                  {elevation?.processing_version ??
                    "Not recorded"}
                </dd>

                <dt>Pixel selection</dt>
                <dd>
                  {elevation?.pixel_selection ??
                    "Not recorded"}
                </dd>

                <dt>Acquisition ID</dt>
                <dd>{acquisition.id}</dd>

                <dt>Completed at</dt>
                <dd>
                  {formatDate(acquisition.finished_at)}
                </dd>

                <dt>Payload SHA256</dt>
                <dd>
                  {acquisition.payload_sha256 ??
                    "Not available"}
                </dd>
              </dl>
            </details>
          </section>
        </>
      )}
    </section>
  );
}
