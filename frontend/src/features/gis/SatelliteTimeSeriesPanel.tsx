import {
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  AlertCircle,
  ChartLine,
  RefreshCw,
} from "lucide-react";

import {
  getSatelliteTimeSeries,
} from "../../api/satellite";

import type {
  NDVITimeSeriesResponse,
} from "../../api/satellite";

import {
  formatNDVI,
  formatPixelFraction,
  formatSatelliteTime,
} from "./satelliteDisplay";

import {
  prepareNDVIChartPoints,
  getNDVIChartSegments,
  getNDVITimeDomain,
} from "./satelliteTimeSeriesDisplay";

import type {
  ChartPoint,
} from "./satelliteTimeSeriesDisplay";

import "../../styles/satellite-timeseries.css";


interface SatelliteTimeSeriesPanelProps {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
  refreshRevision: number;
  availableAcquisitionIds: string[];
  selectedAcquisitionId?: string;
  onSelectAcquisition: (id: string) => void;
}

type TimeSeriesState =
  | {
      status: "loading";
    }
  | {
      status: "error";
    }
  | {
      status: "ready";
      data: NDVITimeSeriesResponse;
    };

function NDVIChart({
  points,
}: {
  points: ChartPoint[];
}) {
  const domain = getNDVITimeDomain(
    points,
  );

  if (!domain) {
    return (
      <p>No historical observations are available.</p>
    );
  }

  const width = 720;

  const left = 55;

  const right = 690;

  const top = 20;

  const bottom = 215;

  const x = (timestamp: number) =>
    left +
    (
      (timestamp - domain[0]) /
      (domain[1] - domain[0])
    ) *
      (right - left);

  const y = (value: number) =>
    bottom -
    ((value + 1) / 2) *
      (bottom - top);

  const meanSegments =
    getNDVIChartSegments(
      points,
      "mean",
    );

  const medianSegments =
    getNDVIChartSegments(
      points,
      "median",
    );

  const ticks = [0, 0.25, 0.5, 0.75, 1]
    .map(
      (fraction) =>
        domain[0] +
        fraction * (domain[1] - domain[0]),
    );

  const dateFormatter =
    new Intl.DateTimeFormat("en-IN", {
      day: "numeric",
      month: "short",
      year: "2-digit",
      timeZone: "UTC",
    });

  return (
    <div className="gf-ndvi-history-chart">

      <svg
        viewBox={`0 0 ${width} 280`}
        role="img"
        aria-label={
          "Historical NDVI chart. " +
          "Mean and median markers show real satellite observations. " +
          "Unavailable observations have separate markers below the axis."
        }
      >

        {[-1, -0.5, 0, 0.5, 1].map(
          (value) => (
            <g key={value}>

              <line
                x1={left}
                x2={right}
                y1={y(value)}
                y2={y(value)}
                className="gf-ndvi-history-gridline"
              />

              <text
                x={left - 10}
                y={y(value) + 4}
                textAnchor="end"
                className="gf-ndvi-history-axis"
              >
                {value.toFixed(1)}
              </text>

            </g>
          ),
        )}

        {meanSegments.map((segment, index) => (
          <line
            key={`mean-${index}`}
            x1={x(segment.from.time)}
            y1={y(segment.from.value)}
            x2={x(segment.to.time)}
            y2={y(segment.to.value)}
            stroke="#55c98d"
            strokeWidth={2}
            strokeDasharray="5 4"
          />
        ))}

        {medianSegments.map((segment, index) => (
          <line
            key={`median-${index}`}
            x1={x(segment.from.time)}
            y1={y(segment.from.value)}
            x2={x(segment.to.time)}
            y2={y(segment.to.value)}
            stroke="#68a9df"
            strokeWidth={1.5}
            strokeDasharray="4 4"
          />
        ))}

        {points.map((point) => (
          <g key={point.observation.observation_id}>

            {point.p10 !== null &&
              point.p90 !== null && (
                <g>
                  <line
                    x1={x(point.time)}
                    x2={x(point.time)}
                    y1={y(point.p10)}
                    y2={y(point.p90)}
                    stroke="#90bda4"
                    strokeWidth={3}
                    opacity={0.75}
                  />
                  <line
                    x1={x(point.time) - 5}
                    x2={x(point.time) + 5}
                    y1={y(point.p10)}
                    y2={y(point.p10)}
                    stroke="#90bda4"
                  />
                  <line
                    x1={x(point.time) - 5}
                    x2={x(point.time) + 5}
                    y1={y(point.p90)}
                    y2={y(point.p90)}
                    stroke="#90bda4"
                  />
                </g>
              )}

            {point.mean !== null && (
              <circle
                cx={x(point.time)}
                cy={y(point.mean)}
                r={5}
                fill="#55c98d"
              >
                <title>
                  {formatSatelliteTime(
                    point.observation.acquisition_time,
                  )}
                  {" — Mean NDVI: "}
                  {formatNDVI(point.mean)}
                </title>
              </circle>
            )}

            {point.median !== null && (
              <circle
                cx={x(point.time)}
                cy={y(point.median)}
                r={4}
                fill="#68a9df"
              >
                <title>
                  Median NDVI: {formatNDVI(point.median)}
                </title>
              </circle>
            )}

            {point.mean === null && (
              <rect
                x={x(point.time) - 4}
                y={250}
                width={8}
                height={8}
                rx={2}
                fill="#d69e2e"
              >
                <title>
                  {formatSatelliteTime(
                    point.observation.acquisition_time,
                  )}
                  {" — NDVI unavailable"}
                </title>
              </rect>
            )}

          </g>
        ))}

        {ticks.map((timestamp) => (
          <g key={timestamp}>

            <line
              x1={x(timestamp)}
              x2={x(timestamp)}
              y1={bottom}
              y2={bottom + 5}
              className="gf-ndvi-history-gridline"
            />

            <text
              x={x(timestamp)}
              y={bottom + 22}
              textAnchor="middle"
              className="gf-ndvi-history-axis"
            >
              {dateFormatter.format(
                new Date(timestamp),
              )}
            </text>

          </g>
        ))}

      </svg>

      <div className="gf-ndvi-history-legend">

        <span>
          <i style={{ backgroundColor: "#55c98d" }} />
          Mean NDVI
        </span>

        <span>
          <i style={{ backgroundColor: "#68a9df" }} />
          Median NDVI
        </span>

        <span>
          <i style={{ backgroundColor: "#90bda4" }} />
          10th–90th percentile
        </span>

        <span>
          <i style={{ backgroundColor: "#d69e2e" }} />
          Unavailable observation
        </span>

      </div>

      <p>
        Dates are positioned chronologically on the UTC
        time axis. Dashed segments connect adjacent usable
        observations for visual comparison only; missing
        observations are not interpolated.
      </p>

    </div>
  );
}

export function SatelliteTimeSeriesPanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
  refreshRevision,
  availableAcquisitionIds,
  selectedAcquisitionId,
  onSelectAcquisition,
}: SatelliteTimeSeriesPanelProps) {
  const [state, setState] =
    useState<TimeSeriesState>({
      status: "loading",
    });

  const [revision, setRevision] =
    useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function loadSeries() {
      try {
        const data =
          await getSatelliteTimeSeries(
            farmId,
            fieldId,
            boundaryVersion,
            controller.signal,
          );

        if (
          data.field_boundary_id !== boundaryId ||
          data.source_code !== "sentinel2_l2a"
        ) {
          throw new Error(
            "Historical field boundary mismatch.",
          );
        }

        if (!controller.signal.aborted) {
          setState({
            status: "ready",
            data,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({
            status: "error",
          });
        }
      }
    }

    void loadSeries();

    return () => controller.abort();
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    refreshRevision,
    revision,
  ]);

  const points = useMemo(
    () =>
      state.status === "ready"
        ? prepareNDVIChartPoints(
            state.data.points,
          )
        : [],
    [state],
  );

  const usableCount = points.filter(
    (point) => point.mean !== null,
  ).length;

  function refreshSeries() {
    setState({
      status: "loading",
    });

    setRevision(
      (current) => current + 1,
    );
  }

  return (
    <article className="gf-satellite-card gf-ndvi-history-panel">

      <header className="gf-ndvi-history-header">

        <div>
          <h3>
            <ChartLine size={17} />
            {" "}
            Historical NDVI monitoring
          </h3>

          <p>
            Stored satellite observations
          </p>
        </div>

        <button
          type="button"
          className="gf-satellite-button"
          disabled={state.status === "loading"}
          onClick={refreshSeries}
        >
          <RefreshCw size={15} />
          Refresh series
        </button>

      </header>

      {state.status === "loading" && (
        <p role="status">
          Loading historical vegetation observations...
        </p>
      )}

      {state.status === "error" && (
        <div
          className="gf-satellite-warning"
          role="alert"
        >
          <AlertCircle size={18} />
          Unable to load historical NDVI observations.
        </div>
      )}

      {state.status === "ready" && (
        <>

          <div className="gf-satellite-detail-grid">

            <div>
              <span>Historical observations</span>
              <strong>{points.length}</strong>
            </div>

            <div>
              <span>Usable observations</span>
              <strong>{usableCount}</strong>
            </div>

            <div>
              <span>Unavailable observations</span>
              <strong>
                {points.length - usableCount}
              </strong>
            </div>

          </div>

          {usableCount < 3 && points.length > 0 && (
            <div className="gf-satellite-warning">
              <AlertCircle size={18} />

              <span>
                Limited historical observations.
                A robust long-term vegetation trend
                cannot yet be established.
              </span>
            </div>
          )}

          {state.data.history_truncated && (
            <p role="status">
              The stored history exceeds the current
              retrieval limit. The chart is incomplete.
            </p>
          )}

          {state.data.processing_versions.length > 1 && (
            <div className="gf-satellite-warning">
              <AlertCircle size={18} />

              <span>
                Multiple processing versions are present.
                Chart segments do not connect observations
                using different processing versions.
              </span>
            </div>
          )}

          <NDVIChart points={points} />

          {points.length > 0 && (
            <div className="gf-ndvi-history-table-wrapper">

              <table className="gf-ndvi-history-table">

                <thead>

                  <tr>
                    <th>Satellite observation</th>
                    <th>Mean</th>
                    <th>Median</th>
                    <th>Valid pixels</th>
                    <th>Coverage</th>
                    <th>Quality</th>
                    <th>Map</th>
                  </tr>

                </thead>

                <tbody>

                  {points.map((point) => {
                    const observation =
                      point.observation;

                    const canSelect =
                      availableAcquisitionIds.includes(
                        observation.acquisition_id,
                      );

                    const isSelected =
                      selectedAcquisitionId ===
                      observation.acquisition_id;

                    return (
                      <tr
                        key={observation.observation_id}
                        className={
                          isSelected
                            ? "gf-ndvi-history-selected"
                            : undefined
                        }
                      >

                        <td>
                          {formatSatelliteTime(
                            observation.acquisition_time,
                          )}
                        </td>

                        <td>
                          {formatNDVI(point.mean)}
                        </td>

                        <td>
                          {formatNDVI(point.median)}
                        </td>

                        <td>
                          {observation.valid_pixel_count?.toLocaleString("en-IN") ??
                            "Unavailable"}
                        </td>

                        <td>
                          {formatPixelFraction(
                            observation.valid_pixel_fraction,
                          )}
                        </td>

                        <td>
                          {point.mean === null
                            ? "Unavailable"
                            : observation.quality_status}
                        </td>

                        <td>

                          <button
                            type="button"
                            className="gf-satellite-button"
                            disabled={
                              !canSelect ||
                              isSelected
                            }
                            onClick={() =>
                              onSelectAcquisition(
                                observation.acquisition_id,
                              )
                            }
                          >
                            {isSelected
                              ? "Selected"
                              : point.mean === null
                                ? "View record"
                                : "View map"}
                          </button>

                        </td>

                      </tr>
                    );
                  })}

                </tbody>

              </table>

            </div>
          )}

          {state.data.duplicate_scene_count > 0 && (
            <p>
              Duplicate satellite scenes removed:
              {" "}
              {state.data.duplicate_scene_count}
            </p>
          )}

          {state.data.excluded_invalid_record_count > 0 && (
            <p>
              Invalid historical records excluded:
              {" "}
              {state.data.excluded_invalid_record_count}
            </p>
          )}

          <p>
            Historical NDVI variability may reflect changes
            in vegetation, crop growth stage, harvesting,
            atmospheric conditions or observation quality.
            NDVI alone does not establish the cause of a
            change.
          </p>

        </>
      )}

    </article>
  );
}
