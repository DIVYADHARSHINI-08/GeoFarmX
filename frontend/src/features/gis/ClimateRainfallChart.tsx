import type {
  ClimateChartPoint,
} from "./climateDisplay";

import {
  formatClimateNumber,
} from "./climateDisplay";

export function ClimateRainfallChart({
  points,
}: {
  points: ClimateChartPoint[];
}) {
  const available = points.flatMap(
    (point) =>
      point.rainfall === null
        ? []
        : [point.rainfall],
  );

  const maximum = Math.max(
    1,
    ...available,
  );

  return (
    <div className="gf-climate-chart">
      <div className="gf-climate-chart-heading">
        <h4>Monthly rainfall</h4>
        <span>mm</span>
      </div>

      {available.length === 0 ? (
        <p className="gf-climate-muted">
          Complete monthly rainfall statistics
          are unavailable.
        </p>
      ) : (
        <div className="gf-climate-chart-scroll">
          <div
            className="gf-climate-bars"
            role="group"
            aria-label="Monthly rainfall totals"
          >
            {points.map((point) => (
              <div
                className="gf-climate-bar-column"
                key={point.label}
              >
                <span className="gf-climate-bar-value">
                  {point.rainfall === null
                    ? "-"
                    : formatClimateNumber(
                        point.rainfall,
                      )}
                </span>

                <div className="gf-climate-bar-track">
                  {point.rainfall === null ? (
                    <span
                      className="gf-climate-missing"
                      title="Incomplete monthly coverage"
                    >
                      -
                    </span>
                  ) : (
                    <div
                      className="gf-climate-bar"
                      title={
                        `${point.displayLabel}: ` +
                        `${point.rainfall} mm`
                      }
                      style={{
                        height:
                          `${point.rainfall / maximum * 100}%`,
                      }}
                    />
                  )}
                </div>

                <span className="gf-climate-chart-label">
                  {point.displayLabel}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <p className="gf-climate-muted">
        Monthly totals require complete daily
        rainfall coverage. Zero rainfall is
        preserved as a valid value.
      </p>
    </div>
  );
}
