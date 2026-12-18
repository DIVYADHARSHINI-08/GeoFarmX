import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  CalendarDays,
  RefreshCw,
  Database,
} from "lucide-react";

import {
  acquireHistoricalClimate,
  getClimateAcquisitions,
  getClimateSummary,
} from "../../api/climate";

import type {
  ClimateBatch,
  ClimatePeriod,
  ClimateSummary,
  ClimateTarget,
  ClimateTimezone,
} from "../../api/climate";

import {
  CLIMATE_METRICS,
  climateCoverage,
  climateMetricValue,
  climateStatusLabel,
  formatClimateNumber,
  isReadableClimateBatch,
  matchesClimateSummary,
  matchesClimateTarget,
  monthLabel,
  prepareClimateMonths,
  validateClimateDateRange,
} from "./climateDisplay";

import {
  ClimateRainfallChart,
} from "./ClimateRainfallChart";

import {
  ClimateTemperatureChart,
} from "./ClimateTemperatureChart";

import "../../styles/climate-intelligence.css";

function PeriodMetrics({
  period,
}: {
  period: ClimatePeriod;
}) {
  return (
    <div className="gf-climate-metrics">
      {CLIMATE_METRICS.map((item) => (
        <div
          className="gf-climate-metric"
          key={item.key}
        >
          <span>{item.label}</span>

          <strong>
            {formatClimateNumber(
              climateMetricValue(
                period.metrics[item.key],
              ),
              item.unit,
            )}
          </strong>
        </div>
      ))}
    </div>
  );
}

function ClimateSummaryView({
  summary,
}: {
  summary: ClimateSummary;
}) {
  const coverage = climateCoverage(
    summary.valid_observation_count,
    summary.observation_count,
  );

  const months = prepareClimateMonths(
    summary.monthly,
  );

  return (
    <>
      <div className="gf-climate-section">
        <div className="gf-climate-section-heading">
          <h4>Historical data coverage</h4>

          <span>
            {climateStatusLabel(summary.status)}
          </span>
        </div>

        <div className="gf-climate-metrics">
          <div className="gf-climate-metric">
            <span>Historical days</span>
            <strong>{summary.daily_record_count}</strong>
          </div>

          <div className="gf-climate-metric">
            <span>Valid observations</span>
            <strong>{summary.valid_observation_count}</strong>
          </div>

          <div className="gf-climate-metric">
            <span>Missing observations</span>
            <strong>{summary.missing_observation_count}</strong>
          </div>

          <div className="gf-climate-metric">
            <span>Data completeness</span>
            <strong>
              {coverage === null
                ? "Unavailable"
                : `${coverage.toFixed(1)}%`}
            </strong>
          </div>
        </div>

        {coverage !== null && (
          <div
            className="gf-climate-progress"
            role="progressbar"
            aria-label="Climate data completeness"
            aria-valuenow={coverage}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div
              style={{
                width: `${coverage}%`,
              }}
            />
          </div>
        )}
      </div>

      {summary.annual.map((period) => (
        <div
          className="gf-climate-section"
          key={period.label}
        >
          <div className="gf-climate-section-heading">
            <h4>Annual climate - {period.label}</h4>
            <span>
              {climateStatusLabel(period.status)}
            </span>
          </div>

          <p className="gf-climate-muted">
            {period.acquired_days} of{" "}
            {period.expected_days} calendar days.
          </p>

          <PeriodMetrics period={period} />

          {period.status !== "complete" && (
            <p className="gf-climate-warning">
              Annual statistics are withheld
              wherever complete yearly
              coverage is unavailable.
            </p>
          )}
        </div>
      ))}

      <div className="gf-climate-chart-grid">
        <ClimateRainfallChart points={months} />

        <ClimateTemperatureChart points={months} />
      </div>

      <div className="gf-climate-section">
        <h4>Monthly climate statistics</h4>

        <div className="gf-climate-table-scroll">
          <table className="gf-climate-table">
            <thead>
              <tr>
                <th>Month</th>
                <th>Rainfall (mm)</th>
                <th>Mean ({"\u00b0C"})</th>
                <th>Minimum ({"\u00b0C"})</th>
                <th>Maximum ({"\u00b0C"})</th>
                <th>Rainy days</th>
                <th>Coverage</th>
              </tr>
            </thead>

            <tbody>
              {summary.monthly.map((period) => (
                <tr key={period.label}>
                  <td>{monthLabel(period.label)}</td>

                  {([
                    "total_rainfall_mm",
                    "mean_temperature_c",
                    "minimum_temperature_c",
                    "maximum_temperature_c",
                    "rainy_days",
                  ] as const).map((key) => (
                    <td key={key}>
                      {formatClimateNumber(
                        climateMetricValue(
                          period.metrics[key],
                        ),
                      )}
                    </td>
                  ))}

                  <td>
                    {period.acquired_days}/
                    {period.expected_days}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="gf-climate-section">
        <h4>Meteorological seasons</h4>

        <p className="gf-climate-muted">
          Standard three-month seasons,
          not local crop calendars.
        </p>

        <div className="gf-climate-season-grid">
          {summary.seasonal.map((period) => (
            <article
              className="gf-climate-season"
              key={period.label}
            >
              <h5>{period.label}</h5>

              <p className="gf-climate-muted">
                {period.start_date} to{" "}
                {period.end_date}
              </p>

              <span>
                {climateStatusLabel(period.status)}
              </span>

              <p>
                Days: {period.acquired_days}/
                {period.expected_days}
              </p>

              <dl>
                <dt>Rainfall</dt>
                <dd>
                  {formatClimateNumber(
                    climateMetricValue(
                      period.metrics.total_rainfall_mm,
                    ),
                    "mm",
                  )}
                </dd>

                <dt>Mean temperature</dt>
                <dd>
                  {formatClimateNumber(
                    climateMetricValue(
                      period.metrics.mean_temperature_c,
                    ),
                    "\u00b0C",
                  )}
                </dd>
              </dl>
            </article>
          ))}
        </div>
      </div>

      <details className="gf-climate-section">
        <summary>Data sources and provenance</summary>

        {summary.batch.sources.map((source) => (
          <div
            key={source.acquisition_id}
            className="gf-climate-source"
          >
            <h5>
              {source.model === "era5_land"
                ? "ERA5-Land"
                : "ERA5"}
            </h5>

            <dl>
              <dt>Provider</dt>
              <dd>{source.provider}</dd>

              <dt>Licence</dt>
              <dd>
                {source.license_identifier ??
                  "Unavailable"}
              </dd>

              <dt>Native spatial resolution</dt>
              <dd>
                {source.nominal_resolution_degrees}
                {"\u00b0"}
              </dd>

              <dt>Evidence</dt>
              <dd>Historical reanalysis</dd>

              <dt>Spatial support</dt>
              <dd>Grid cell</dd>

              <dt>Original payload SHA256</dt>
              <dd className="gf-climate-checksum">
                {summary.source_provenance[
                  source.model
                ]?.payload_sha256 ?? "Unavailable"}
              </dd>
            </dl>

            <p className="gf-climate-muted">
              {source.attribution}
            </p>
          </div>
        ))}

        <p className="gf-climate-muted">
          Processing version:{" "}
          {summary.processing_version}
        </p>

        <p className="gf-climate-muted">
          Rainy day threshold:{" "}
          {summary.rainy_day_threshold_mm} mm
        </p>
      </details>

      <div className="gf-climate-section">
        <h4>Interpretation limitations</h4>

        <ul className="gf-climate-limitations">
          {summary.limitations.map((limitation) => (
            <li key={limitation}>
              {limitation}
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

function ClimatePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: ClimateTarget) {
  const target = {
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
  };

  const previousYear =
    new Date().getUTCFullYear() - 1;

  const [startDate, setStartDate] =
    useState(`${previousYear}-01-01`);

  const [endDate, setEndDate] =
    useState(`${previousYear}-12-31`);

  const [timezone, setTimezone] =
    useState<ClimateTimezone>("Asia/Kolkata");

  const [consent, setConsent] =
    useState(false);

  const [revision, setRevision] =
    useState(0);

  const [selectedId, setSelectedId] =
    useState("");

  const [busy, setBusy] =
    useState(false);

  const [notice, setNotice] =
    useState("");

  const [history, setHistory] =
    useState<{
      revision: number;
      data: ClimateBatch[];
      error: string;
    } | null>(null);

  const [loaded, setLoaded] =
    useState<{
      batchId: string;
      revision: number;
      data: ClimateSummary | null;
      error: string;
    } | null>(null);

  const acquisitionRequest =
    useRef<AbortController | null>(null);

  const acquisitionLock = useRef(false);

  useEffect(() => {
    return () => {
      acquisitionRequest.current?.abort();
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    const currentTarget = {
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    };

    void getClimateAcquisitions(
      currentTarget,
      controller.signal,
    )
      .then((data) => {
        if (controller.signal.aborted) return;

        if (
          !Array.isArray(data) ||
          !data.every(
            (batch) => matchesClimateTarget(
              batch,
              currentTarget,
            ),
          )
        ) {
          throw new Error(
            "Climate boundary mismatch.",
          );
        }

        setHistory({
          revision,
          data,
          error: "",
        });
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHistory({
            revision,
            data: [],
            error:
              "Unable to load climate acquisition history.",
          });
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

  const currentHistory =
    history?.revision === revision
      ? history
      : null;

  const readable = (
    currentHistory?.data ?? []
  ).filter(isReadableClimateBatch);

  const selected =
    readable.find(
      (batch) => batch.batch_id === selectedId,
    ) ?? readable[0];

  const batchId = selected?.batch_id ?? "";

  useEffect(() => {
    if (!batchId) return;

    const controller = new AbortController();

    const currentTarget = {
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    };

    const selectedBatch = history?.data.find(
      (batch) => batch.batch_id === batchId,
    );

    if (!selectedBatch) return;

    void getClimateSummary(
      currentTarget,
      batchId,
      controller.signal,
    )
      .then((data) => {
        if (controller.signal.aborted) return;

        if (
          !matchesClimateSummary(
            data,
            selectedBatch,
            currentTarget,
          )
        ) {
          throw new Error(
            "Climate summary identity mismatch.",
          );
        }

        setLoaded({
          batchId,
          revision,
          data,
          error: "",
        });
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoaded({
            batchId,
            revision,
            data: null,
            error:
              "Unable to retrieve a verified climate summary.",
          });
        }
      });

    return () => controller.abort();
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    batchId,
    revision,
    history,
  ]);

  const currentSummary =
    loaded?.batchId === batchId &&
    loaded.revision === revision
      ? loaded
      : null;

  const rangeError = validateClimateDateRange(
    startDate,
    endDate,
  );

  async function handleAcquisition() {
    if (
      !consent ||
      rangeError ||
      acquisitionLock.current
    ) {
      return;
    }

    acquisitionLock.current = true;

    const controller = new AbortController();

    acquisitionRequest.current = controller;

    setBusy(true);
    setNotice("");

    try {
      const result = await acquireHistoricalClimate(
        target,
        {
          start_date: startDate,
          end_date: endDate,
          timezone,
          provider_coordinate_sharing_confirmed: true,
          refresh: false,
        },
        controller.signal,
      );

      if (controller.signal.aborted) return;

      if (
        !matchesClimateTarget(result, target)
      ) {
        throw new Error(
          "Unexpected acquisition boundary.",
        );
      }

      if (isReadableClimateBatch(result)) {
        setSelectedId(result.batch_id);

        setNotice(
          "Climate acquisition is available. " +
          "Existing stored data are reused when possible.",
        );
      } else {
        setNotice(
          climateStatusLabel(result.status),
        );
      }
    } catch {
      if (!controller.signal.aborted) {
        setNotice(
          "Acquisition could not be confirmed. " +
          "Refresh the stored history before retrying.",
        );
      }
    } finally {
      acquisitionLock.current = false;

      if (!controller.signal.aborted) {
        setBusy(false);
        setConsent(false);
        setRevision((value) => value + 1);
      }

      if (
        acquisitionRequest.current === controller
      ) {
        acquisitionRequest.current = null;
      }
    }
  }

  return (
    <section
      className="gf-climate-panel"
      aria-label="Historical Climate Intelligence"
      aria-busy={
        busy ||
        !currentHistory ||
        Boolean(batchId && !currentSummary)
      }
    >
      <header className="gf-climate-header">
        <div className="gf-climate-heading">
          <div className="gf-climate-icon">
            <CalendarDays
              size={22}
              aria-hidden="true"
            />
          </div>

          <div>
            <h3>Historical Climate Intelligence</h3>

            <p>
              ERA5 and ERA5-Land historical
              reanalysis
            </p>
          </div>
        </div>

        <button
          type="button"
          className="gf-climate-button"
          disabled={busy}
          onClick={() =>
            setRevision((value) => value + 1)
          }
        >
          <RefreshCw
            size={15}
            aria-hidden="true"
          />
          Refresh history
        </button>
      </header>

      <div className="gf-climate-section">
        <div className="gf-climate-section-heading">
          <h4>Historical date range</h4>

          <span>
            Boundary version {boundaryVersion}
          </span>
        </div>

        <div className="gf-climate-controls">
          <label>
            Start date

            <input
              type="date"
              min="1950-01-01"
              value={startDate}
              disabled={busy}
              onChange={(event) => {
                setStartDate(event.target.value);
                setConsent(false);
              }}
            />
          </label>

          <label>
            End date

            <input
              type="date"
              min={startDate}
              value={endDate}
              disabled={busy}
              onChange={(event) => {
                setEndDate(event.target.value);
                setConsent(false);
              }}
            />
          </label>

          <label>
            Timezone

            <select
              value={timezone}
              disabled={busy}
              onChange={(event) => {
                setTimezone(
                  event.target.value === "UTC"
                    ? "UTC"
                    : "Asia/Kolkata",
                );

                setConsent(false);
              }}
            >
              <option value="Asia/Kolkata">
                Asia/Kolkata
              </option>

              <option value="UTC">
                UTC
              </option>
            </select>
          </label>
        </div>

        {rangeError && (
          <p className="gf-climate-warning">
            {rangeError}
          </p>
        )}

        <label className="gf-climate-consent">
          <input
            type="checkbox"
            checked={consent}
            disabled={busy}
            onChange={(event) =>
              setConsent(event.target.checked)
            }
          />

          <span>
            I consent to sharing the registered
            field representative coordinates
            with Open-Meteo if new historical
            climate retrieval is required.
          </span>
        </label>

        <button
          type="button"
          className="gf-climate-button gf-climate-primary"
          disabled={
            busy ||
            !consent ||
            Boolean(rangeError)
          }
          onClick={() => void handleAcquisition()}
        >
          <Database
            size={16}
            aria-hidden="true"
          />

          {busy
            ? "Retrieving climate data..."
            : "Retrieve historical climate"}
        </button>

        {notice && (
          <p role="status">{notice}</p>
        )}
      </div>

      {!currentHistory && (
        <p role="status">
          Loading stored climate history...
        </p>
      )}

      {currentHistory?.error && (
        <p
          className="gf-climate-warning"
          role="alert"
        >
          {currentHistory.error}
        </p>
      )}

      {currentHistory && !currentHistory.error && (
        <div className="gf-climate-section">
          <h4>Stored climate acquisitions</h4>

          {readable.length === 0 ? (
            <p className="gf-climate-muted">
              Historical climate data are not yet
              available for this registered
              boundary.
            </p>
          ) : (
            <label className="gf-climate-history">
              Select acquisition

              <select
                value={batchId}
                disabled={busy}
                onChange={(event) =>
                  setSelectedId(event.target.value)
                }
              >
                {readable.map((batch) => (
                  <option
                    key={batch.batch_id}
                    value={batch.batch_id}
                  >
                    {batch.start_date} to{" "}
                    {batch.end_date} -{" "}
                    {batch.timezone} -{" "}
                    {batch.sources[0]?.finished_at ??
                      batch.batch_id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
          )}

          {currentHistory.data
            .filter(
              (batch) => !isReadableClimateBatch(batch),
            )
            .map((batch) => (
              <p
                key={batch.batch_id}
                className="gf-climate-warning"
              >
                {batch.start_date} to{" "}
                {batch.end_date}:{" "}
                {climateStatusLabel(batch.status)}
              </p>
            ))}

          <p className="gf-climate-muted">
            Showing up to 50 recent acquisition
            batches for this boundary.
          </p>
        </div>
      )}

      {batchId && !currentSummary && (
        <p role="status">
          Loading verified climate statistics...
        </p>
      )}

      {currentSummary?.error && (
        <p
          className="gf-climate-warning"
          role="alert"
        >
          {currentSummary.error}
        </p>
      )}

      {currentSummary?.data && (
        <ClimateSummaryView
          summary={currentSummary.data}
        />
      )}
    </section>
  );
}

export function ClimateIntelligencePanel(
  target: ClimateTarget,
) {
  return (
    <ClimatePanel
      key={JSON.stringify([
        target.farmId,
        target.fieldId,
        target.boundaryId,
        target.boundaryVersion,
      ])}
      {...target}
    />
  );
}
