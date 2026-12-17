import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  CloudSun,
  CloudRain,
  Droplets,
  Thermometer,
  Wind,
  RefreshCw,
  Database,
  Info,
} from "lucide-react";

import {
  acquireWeather,
  getWeatherAcquisitions,
  getWeatherObservations,
  WEATHER_VARIABLES,
} from "../../api/weather";

import type {
  WeatherAcquisition,
  WeatherObservation,
  WeatherTarget,
  WeatherVariable,
} from "../../api/weather";

import {
  WEATHER_METADATA,
  validWeatherValue,
  weatherSeries,
  summarizeWeather,
  rainfallTotal,
  formatWeatherValue,
  formatWeatherTime,
} from "./weatherDisplay";

import "../../styles/weather-intelligence.css";

const variableIcons = {
  temperature_2m: Thermometer,
  precipitation: CloudRain,
  relative_humidity_2m: Droplets,
  wind_speed_10m: Wind,
};

function WeatherChart({
  variable,
  observations,
}: {
  variable: WeatherVariable;
  observations: WeatherObservation[];
}) {
  const metadata = WEATHER_METADATA[variable];

  const series = weatherSeries(
    observations,
    variable,
  );

  const summary = summarizeWeather(series);

  const available = series
    .map(validWeatherValue)
    .filter((value): value is number => value !== null);

  if (available.length === 0) {
    return (
      <div className="gf-weather-empty">
        No available {metadata.label.toLowerCase()} observations.
      </div>
    );
  }

  const width = 600;
  const height = 180;
  const left = 56;
  const right = 16;
  const top = 20;
  const bottom = 30;

  const min = variable === "precipitation"
    ? 0
    : Math.min(...available);

  const max = Math.max(...available);

  const range = max - min || 1;

  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;

  const timestamps = series.map(
    (item) => Date.parse(item.valid_to),
  );

  const first = timestamps[0];
  const last = timestamps[timestamps.length - 1];

  const timeRange = last - first || 1;

  const x = (index: number) =>
    left + ((timestamps[index] - first) / timeRange) * chartWidth;

  const y = (value: number) =>
    top + chartHeight -
    ((value - min) / range) * chartHeight;

  const segments: string[][] = [];

  let currentSegment: string[] = [];

  series.forEach((item, index) => {
    const value = validWeatherValue(item);

    const gap =
      index > 0 &&
      timestamps[index] - timestamps[index - 1] >
        3_600_000;

    if (value === null || gap) {
      if (currentSegment.length > 0) {
        segments.push(currentSegment);
        currentSegment = [];
      }

      if (value === null) return;
    }

    currentSegment.push(`${x(index)},${y(value)}`);
  });

  if (currentSegment.length > 0) {
    segments.push(currentSegment);
  }

  return (
    <div>
      <svg
        className="gf-weather-chart"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${metadata.label} hourly forecast`}
      >
        {[0, 1, 2, 3, 4].map((tick) => {
          const value = min + (range * tick) / 4;
          const position = y(value);

          return (
            <g key={tick}>
              <line
                x1={left}
                x2={width - right}
                y1={position}
                y2={position}
                stroke="currentColor"
                opacity={0.12}
              />
              <text
                x={left - 8}
                y={position + 4}
                textAnchor="end"
                fontSize="11"
                fill="currentColor"
              >
                {Number(value.toFixed(1))}
              </text>
            </g>
          );
        })}

        {variable === "precipitation"
          ? series.map((item, index) => {
              const value = validWeatherValue(item);

              if (value === null) return null;

              const barWidth = Math.min(
                8,
                chartWidth / Math.max(series.length, 1),
              );

              return (
                <rect
                  key={item.id}
                  x={x(index) - barWidth / 2}
                  y={y(value)}
                  width={barWidth}
                  height={Math.max(0, y(0) - y(value))}
                  fill={metadata.color}
                  rx="2"
                >
                  <title>
                    {`${formatWeatherTime(item.valid_to)}: ${value} ${metadata.displayUnit}`}
                  </title>
                </rect>
              );
            })
          : segments.map((segment, index) => (
              <polyline
                key={index}
                points={segment.join(" ")}
                fill="none"
                stroke={metadata.color}
                strokeWidth="2.5"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            ))}

        {variable !== "precipitation" &&
          series.map((item, index) => {
            const value = validWeatherValue(item);

            if (value === null) return null;

            return (
              <circle
                key={item.id}
                cx={x(index)}
                cy={y(value)}
                r="2.5"
                fill={metadata.color}
              >
                <title>
                  {`${formatWeatherTime(item.valid_to)}: ${value} ${metadata.displayUnit}`}
                </title>
              </circle>
            );
          })}
      </svg>

      <div className="gf-weather-chart-labels">
        <span>{formatWeatherTime(series[0].valid_to)}</span>
        <span>
          {formatWeatherTime(
            series[series.length - 1].valid_to,
          )}
        </span>
      </div>

      <p className="gf-weather-muted">
        {summary.available} of {summary.count} observations available.
        Missing observations are not interpolated.
      </p>
    </div>
  );
}

export function WeatherIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: WeatherTarget) {
  const target = {
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
  };

  const [history, setHistory] = useState<
    WeatherAcquisition[] | null
  >(null);

  const [historyError, setHistoryError] =
    useState("");

  const [selectedId, setSelectedId] =
    useState("");

  const [forecastDays, setForecastDays] =
    useState<1 | 2 | 3>(1);

  const [confirmed, setConfirmed] =
    useState(false);

  const [busy, setBusy] = useState(false);

  const [message, setMessage] = useState("");

  const [revision, setRevision] = useState(0);

  const [loaded, setLoaded] = useState<{
    acquisitionId: string;
    data: WeatherObservation[];
    error: string;
  } | null>(null);

  const acquisitionLock = useRef(false);

  const successfulHistory = (history ?? [])
    .filter((item) => item.status === "succeeded")
    .sort(
      (a, b) =>
        Date.parse(b.started_at) -
        Date.parse(a.started_at),
    );

  const selected =
    successfulHistory.find(
      (item) => item.id === selectedId,
    ) ?? successfulHistory[0];

  const acquisitionId = selected?.id ?? "";

  const observations =
    loaded?.acquisitionId === acquisitionId
      ? loaded.data
      : [];

  useEffect(() => {
    const controller = new AbortController();

    getWeatherAcquisitions(
      { farmId, fieldId, boundaryId, boundaryVersion },
      controller.signal,
    )
      .then((result) => {
        if (!controller.signal.aborted) {
          setHistory(result);
          setHistoryError("");
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHistoryError(
            "Unable to retrieve weather acquisition history.",
          );
        }
      });

    return () => controller.abort();
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    revision,
  ]);

  useEffect(() => {
    if (!acquisitionId) return;

    const controller = new AbortController();

    getWeatherObservations(
      { farmId, fieldId, boundaryId, boundaryVersion },
      acquisitionId,
      controller.signal,
    )
      .then((data) => {
        if (!controller.signal.aborted) {
          setLoaded({
            acquisitionId,
            data,
            error: "",
          });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoaded({
            acquisitionId,
            data: [],
            error: "Unable to retrieve stored weather observations.",
          });
        }
      });

    return () => controller.abort();
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    acquisitionId,
    revision,
  ]);

  async function handleAcquisition() {
    if (
      !confirmed ||
      busy ||
      acquisitionLock.current
    ) return;

    acquisitionLock.current = true;
    setBusy(true);
    setMessage("");

    try {
      const result = await acquireWeather(
        target,
        forecastDays,
        confirmed,
      );

      if (result.status === "succeeded") {
        setSelectedId(result.id);

        setMessage(
          "Weather forecast acquired and stored successfully.",
        );
      } else {
        setMessage(
          `Acquisition status: ${result.status}. ` +
          `Details: ${result.error_code ?? "Not provided"}`,
        );
      }
    } catch {
      setMessage(
        "Acquisition could not be confirmed. " +
        "Check API access and acquisition history before retrying.",
      );
    } finally {
      setConfirmed(false);
      setRevision((previous) => previous + 1);
      acquisitionLock.current = false;
      setBusy(false);
    }
  }

  const loadingObservations =
    Boolean(acquisitionId) &&
    loaded?.acquisitionId !== acquisitionId;

  const missingCount = observations.filter(
    (item) => validWeatherValue(item) === null,
  ).length;

  const qualityStatuses = [
    ...new Set(
      observations.map((item) => item.quality_status),
    ),
  ];

  const uncertaintyNotes = [
    ...new Set(
      observations
        .map((item) => item.uncertainty_note)
        .filter((item): item is string => Boolean(item)),
    ),
  ];

  const issueTimes = [
    ...new Set(
      observations
        .map((item) => item.issued_at)
        .filter((item): item is string => Boolean(item)),
    ),
  ];

  const issueTimeMissing = observations.some(
    (item) => item.issued_at === null,
  );

  return (
    <section className="gf-weather-panel">
      <header className="gf-weather-header">
        <div>
          <h3>
            <CloudSun size={23} />
            Weather Intelligence
          </h3>

          <p>
            Field boundary version {boundaryVersion}
            {" | "}Model-based weather forecasts
          </p>
        </div>

        <span className="gf-weather-source">
          Open-Meteo
        </span>
      </header>

      <div className="gf-weather-controls">
        <label>
          Forecast period
          <select
            value={forecastDays}
            disabled={busy}
            onChange={(event) =>
              setForecastDays(
                Number(event.target.value) as 1 | 2 | 3,
              )
            }
          >
            <option value={1}>1 day</option>
            <option value={2}>2 days</option>
            <option value={3}>3 days</option>
          </select>
        </label>

        <button
          type="button"
          className="gf-weather-primary"
          disabled={!confirmed || busy}
          onClick={handleAcquisition}
        >
          <RefreshCw size={16} />
          {busy ? "Acquiring forecast..." : "Acquire Weather"}
        </button>

        <button
          type="button"
          disabled={busy}
          className="gf-weather-secondary"
          onClick={() =>
            setRevision((previous) => previous + 1)
          }
        >
          Refresh history
        </button>
      </div>

      <label className="gf-weather-consent">
        <input
          type="checkbox"
          checked={confirmed}
          disabled={busy}
          onChange={(event) =>
            setConfirmed(event.target.checked)
          }
        />

        I confirm that this field's representative coordinates
        may be shared with Open-Meteo for weather acquisition.
      </label>

      {message && (
        <p className="gf-weather-notice" role="status">
          {message}
        </p>
      )}

      {historyError && (
        <p className="gf-weather-error" role="alert">
          {historyError}
        </p>
      )}

      {!history && !historyError && (
        <p className="gf-weather-muted">
          Loading acquisition history...
        </p>
      )}

      {history && successfulHistory.length === 0 && (
        <div className="gf-weather-empty">
          <CloudSun size={32} />

          <strong>No acquired weather forecasts</strong>

          <p>
            Acquire weather to load real observations for this field.
          </p>
        </div>
      )}

      {history && history.length > 0 && (
        <details className="gf-weather-details">
          <summary>Acquisition history</summary>

          <div className="gf-weather-table-wrap">
            <table className="gf-weather-table">
              <thead>
                <tr>
                  <th>Acquired</th>
                  <th>Provider</th>
                  <th>Status</th>
                  <th>Details</th>
                </tr>
              </thead>

              <tbody>
                {[...history]
                  .sort(
                    (a, b) =>
                      Date.parse(b.started_at) -
                      Date.parse(a.started_at),
                  )
                  .map((item) => (
                    <tr key={item.id}>
                      <td>
                        {formatWeatherTime(item.started_at)}
                      </td>
                      <td>{item.provider_snapshot}</td>
                      <td>{item.status}</td>
                      <td>{item.error_code ?? "None"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </details>
      )}

      {selected && (
        <>
          <label className="gf-weather-selector">
            Stored forecast

            <select
              value={acquisitionId}
              onChange={(event) =>
                setSelectedId(event.target.value)
              }
            >
              {successfulHistory.map((item) => (
                <option key={item.id} value={item.id}>
                  {formatWeatherTime(item.started_at)}
                  {" - "}
                  {item.provider_snapshot}
                </option>
              ))}
            </select>
          </label>

          {loadingObservations && (
            <p>Loading stored observations...</p>
          )}

          {loaded?.acquisitionId === acquisitionId &&
            loaded.error && (
              <p className="gf-weather-error" role="alert">
                {loaded.error}
              </p>
            )}

          {loaded?.acquisitionId === acquisitionId &&
            !loaded.error &&
            observations.length === 0 && (
              <p>No observations were returned.</p>
            )}

          {observations.length > 0 && (
            <>
              <div className="gf-weather-metrics">
                {WEATHER_VARIABLES.map((variable) => {
                  const metadata =
                    WEATHER_METADATA[variable];

                  const Icon = variableIcons[variable];

                  const series = weatherSeries(
                    observations,
                    variable,
                  );

                  const statistics =
                    summarizeWeather(series);

                  const value = variable === "precipitation"
                    ? rainfallTotal(series)
                    : statistics.average;

                  return (
                    <article
                      className="gf-weather-metric"
                      key={variable}
                    >
                      <div className="gf-weather-metric-label">
                        <Icon
                          size={20}
                          color={metadata.color}
                        />
                        {metadata.label}
                      </div>

                      <strong>
                        {formatWeatherValue(value)}

                        {value !== null && (
                          <small>
                            {" "}{metadata.displayUnit}
                          </small>
                        )}
                      </strong>

                      <span>
                        {variable === "precipitation"
                          ? "Sum of contiguous returned intervals"
                          : "Forecast period mean"}
                      </span>

                      <small>
                        {statistics.available} available
                        {" / "}
                        {statistics.count} returned
                      </small>
                    </article>
                  );
                })}
              </div>

              <div className="gf-weather-charts">
                {WEATHER_VARIABLES.map((variable) => (
                  <article
                    className="gf-weather-chart-card"
                    key={variable}
                  >
                    <h4>
                      {WEATHER_METADATA[variable].label}
                      {" ("}
                      {WEATHER_METADATA[variable].displayUnit}
                      {")"}
                    </h4>

                    <WeatherChart
                      variable={variable}
                      observations={observations}
                    />
                  </article>
                ))}
              </div>

              <details className="gf-weather-details">
                <summary>
                  Hourly weather observations
                  {" ("}{observations.length}{")"}
                </summary>

                <div className="gf-weather-table-wrap">
                  <table className="gf-weather-table">
                    <thead>
                      <tr>
                        <th>Valid from</th>
                        <th>Valid to</th>
                        <th>Variable</th>
                        <th>Value</th>
                        <th>Unit</th>
                        <th>Quality</th>
                        <th>Status</th>
                      </tr>
                    </thead>

                    <tbody>
                      {observations.map((item) => (
                        <tr key={item.id}>
                          <td>
                            {formatWeatherTime(item.valid_from)}
                          </td>

                          <td>
                            {formatWeatherTime(item.valid_to)}
                          </td>

                          <td>{item.variable_code_snapshot}</td>

                          <td>
                            {formatWeatherValue(
                              validWeatherValue(item),
                            )}
                          </td>

                          <td>{item.unit ?? "Unknown"}</td>

                          <td>{item.quality_status}</td>

                          <td>
                            {item.missing_reason ??
                              item.value_status}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>

              <div className="gf-weather-provenance">
                <h4>
                  <Database size={18} />
                  Weather data provenance
                </h4>

                <dl>
                  <dt>Provider</dt>
                  <dd>{selected.provider_snapshot}</dd>

                  <dt>Source</dt>
                  <dd>{selected.source_code_snapshot}</dd>

                  <dt>Acquisition time</dt>
                  <dd>
                    {formatWeatherTime(selected.started_at)}
                  </dd>

                  <dt>Issue time</dt>
                  <dd>
                    {issueTimes.length > 0
                      ? issueTimes.map(formatWeatherTime).join(", ")
                      : "Not provided"}

                    {issueTimeMissing && issueTimes.length > 0 &&
                      " (Some issue times missing)"}
                  </dd>

                  <dt>Evidence type</dt>
                  <dd>
                    {[...new Set(
                      observations.map(
                        (item) => item.evidence_type,
                      ),
                    )].join(", ")}
                  </dd>

                  <dt>Spatial support</dt>
                  <dd>
                    {[...new Set(
                      observations.map(
                        (item) => item.spatial_support,
                      ),
                    )].join(", ")}
                  </dd>

                  <dt>Quality status</dt>
                  <dd>{qualityStatuses.join(", ")}</dd>

                  <dt>Missing observations</dt>
                  <dd>{missingCount} / {observations.length}</dd>

                  <dt>Raw payload SHA-256</dt>
                  <dd className="gf-weather-checksum">
                    {selected.payload_sha256 ?? "Unavailable"}
                  </dd>
                </dl>

                <p>
                  Data attribution:{" "}
                  <a
                    href="https://open-meteo.com/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open-Meteo
                  </a>
                  {" | "}CC BY 4.0.
                </p>
              </div>

              <div className="gf-weather-notice">
                <Info size={18} />

                <div>
                  <strong>Interpretation limitations</strong>

                  <p>
                    These forecasts are model-derived point estimates.
                    They are not direct field measurements.
                    Acquisition time is not forecast issue time.
                    Missing values are not replaced with zero.
                  </p>

                  {uncertaintyNotes.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                </div>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
