import type {
  ClimateChartPoint,
} from "./climateDisplay";

import {
  temperatureSegments,
} from "./climateDisplay";

const SERIES = [
  {
    key: "maximum",
    label: "Maximum",
    color: "#f5a66a",
  },
  {
    key: "mean",
    label: "Mean",
    color: "#45cb91",
  },
  {
    key: "minimum",
    label: "Minimum",
    color: "#6ab5e8",
  },
] as const;

export function ClimateTemperatureChart({
  points,
}: {
  points: ClimateChartPoint[];
}) {
  const values = points.flatMap(
    (point) =>
      SERIES.flatMap((series) => {
        const value = point[series.key];

        return value === null
          ? []
          : [value];
      }),
  );

  const width = 760;
  const height = 245;

  const left = 48;
  const right = 30;
  const top = 14;
  const bottom = 42;

  const chartWidth =
    width - left - right;

  const chartHeight =
    height - top - bottom;

  const low = Math.floor(
    Math.min(...values, Infinity) / 5,
  ) * 5 - 5;

  const high = Math.ceil(
    Math.max(...values, -Infinity) / 5,
  ) * 5 + 5;

  function x(index: number) {
    return points.length <= 1
      ? left + chartWidth / 2
      : left +
          index / (points.length - 1) *
          chartWidth;
  }

  function y(value: number) {
    return (
      top +
      (high - value) /
        (high - low) *
        chartHeight
    );
  }

  return (
    <div className="gf-climate-chart">
      <div className="gf-climate-chart-heading">
        <h4>Monthly temperature trends</h4>
        <span>{"\u00b0C"}</span>
      </div>

      {values.length === 0 ? (
        <p className="gf-climate-muted">
          Complete monthly temperature
          statistics are unavailable.
        </p>
      ) : (
        <>
          <div className="gf-climate-legend">
            {SERIES.map((series) => (
              <span key={series.key}>
                <i
                  style={{
                    background: series.color,
                  }}
                />
                {series.label}
              </span>
            ))}
          </div>

          <div className="gf-climate-chart-scroll">
            <svg
              className="gf-climate-temperature-svg"
              viewBox={`0 0 ${width} ${height}`}
              role="img"
              aria-label="Monthly minimum, mean and maximum temperature trends"
            >
              {[0, 1, 2, 3, 4].map((index) => {
                const value =
                  low + (high - low) * index / 4;

                const position = y(value);

                return (
                  <g key={index}>
                    <line
                      className="gf-climate-gridline"
                      x1={left}
                      y1={position}
                      x2={width - right}
                      y2={position}
                    />

                    <text
                      x={left - 8}
                      y={position + 4}
                      textAnchor="end"
                      className="gf-climate-axis"
                    >
                      {value.toFixed(1)}
                    </text>
                  </g>
                );
              })}

              {points.map((point, index) => (
                <text
                  key={point.label}
                  x={x(index)}
                  y={height - 15}
                  textAnchor="middle"
                  className="gf-climate-axis"
                >
                  {point.displayLabel}
                </text>
              ))}

              {SERIES.map((series) => (
                <g key={series.key}>
                  {temperatureSegments(
                    points,
                    series.key,
                  ).map((segment, index) => {
                    const coordinates = segment.map(
                      (pointIndex) => (
                        `${x(pointIndex)},` +
                        `${y(points[pointIndex][series.key]!)}`
                      ),
                    ).join(" ");

                    return (
                      <polyline
                        key={index}
                        points={coordinates}
                        fill="none"
                        stroke={series.color}
                        strokeWidth={2.4}
                        strokeLinejoin="round"
                      />
                    );
                  })}

                  {points.map((point, index) => {
                    const value = point[series.key];

                    if (value === null) {
                      return null;
                    }

                    return (
                      <circle
                        key={point.label}
                        cx={x(index)}
                        cy={y(value)}
                        r={3.5}
                        fill={series.color}
                      >
                        <title>
                          {point.displayLabel}:{" "}
                          {series.label}{" "}
                          {value.toFixed(2)}{" "}
                          {"\u00b0C"}
                        </title>
                      </circle>
                    );
                  })}
                </g>
              ))}
            </svg>
          </div>
        </>
      )}

      <p className="gf-climate-muted">
        Lines are interrupted wherever
        historical coverage is incomplete.
        No missing temperature values are
        interpolated.
      </p>
    </div>
  );
}
