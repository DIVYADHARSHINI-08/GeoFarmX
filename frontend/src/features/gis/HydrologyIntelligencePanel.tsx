import {
  useEffect,
  useState,
} from "react";

import {
  Droplets,
  RefreshCw,
  AlertTriangle,
  Info,
  CheckCircle2,
  ArrowDown,
} from "lucide-react";

import {
  getHydrology,
} from "../../api/hydrology";

import type {
  HydrologyTarget,
  HydrologyResponse,
  HydrologicalBasin,
  HydrologicalLevel,
  HydrologicalDataset,
} from "../../api/hydrology";

import {
  validCoverage,
  formatHydrologyCoverage,
  formatHydrologyNumber,
  formatHydrologyDate,
  hydrologyStatusLabel,
  hydrologyStatusMessage,
  hydrologyQualityLabel,
  matchesHydrologyTarget,
} from "./hydrologyDisplay";

import "../../styles/hydrology-intelligence.css";


type RequestState =
  | {
      key: string;
      status: "success";
      data: HydrologyResponse;
    }
  | {
      key: string;
      status: "error";
      message: string;
    };


function Metric({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="gf-hydro-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}


function BasinDetails({
  basin,
}: {
  basin: HydrologicalBasin;
}) {
  return (
    <details className="gf-hydro-basin">
      <summary>
        Basin {basin.basin_id}
        {" - "}
        {formatHydrologyCoverage(
          basin.field_coverage_percent,
        )}
      </summary>

      <div className="gf-hydro-metrics">
        <Metric
          label="Pfafstetter code"
          value={basin.pfaf_id}
        />

        <Metric
          label="Sub-basin area"
          value={formatHydrologyNumber(
            basin.sub_basin_area_km2,
            "km²",
          )}
        />

        <Metric
          label="Upstream contributing area"
          value={formatHydrologyNumber(
            basin.upstream_area_km2,
            "km²",
          )}
        />

        <Metric
          label="Field intersection"
          value={formatHydrologyNumber(
            basin.intersection_area_m2 / 10000,
            "ha",
          )}
        />

        <Metric
          label="Next downstream basin"
          value={
            basin.next_downstream_id ??
            "Unavailable"
          }
        />

        <Metric
          label="Main basin"
          value={
            basin.main_basin_id ??
            "Unavailable"
          }
        />
      </div>

      <p className="gf-hydro-muted">
        Geometry:{" "}
        {basin.geometry_repaired
          ? "Screened repaired geometry"
          : "Original valid source geometry"}
      </p>

      {basin.geometry_repaired &&
        basin.geometry_repair && (
          <div className="gf-hydro-warning">
            <AlertTriangle
              size={18}
              aria-hidden="true"
            />

            <div>
              <strong>
                Geometry repair provenance
              </strong>

              <p>
                Method:{" "}
                {basin.geometry_repair.repair_method ??
                  "Unavailable"}
              </p>

              <p>
                Diagnostic area change:{" "}
                {formatHydrologyNumber(
                  basin.geometry_repair.area_change_percent,
                  "%",
                )}
              </p>

              <p>
                Computational screening does not
                establish ground-truth accuracy.
              </p>

              <span className="gf-hydro-hash">
                Repair audit SHA-256:{" "}
                {basin.geometry_repair.repair_report_sha256}
              </span>
            </div>
          </div>
        )}
    </details>
  );
}


function LevelCard({
  level,
}: {
  level: HydrologicalLevel;
}) {
  const coverage = validCoverage(
    level.combined_coverage_percent,
  );

  const dominant = level.basins.find(
    (basin) =>
      basin.basin_id === level.dominant_basin_id,
  );

  return (
    <article className="gf-hydro-level">
      <header className="gf-hydro-level-heading">
        <div>
          <h4>HydroBASINS Level {level.level}</h4>

          <p>
            {level.level === 6
              ? "Broader watershed"
              : "Finer sub-watershed"}
          </p>
        </div>

        <span
          className="gf-hydro-status"
          data-status={level.status}
        >
          {hydrologyStatusLabel(level.status)}
        </span>
      </header>

      <div className="gf-hydro-coverage">
        <span>Combined field coverage</span>

        <strong>
          {formatHydrologyCoverage(
            level.combined_coverage_percent,
          )}
        </strong>

        {coverage !== null && (
          <progress
            max={100}
            value={coverage}
            aria-label={
              `Level ${level.level} field coverage`
            }
          />
        )}
      </div>

      <div className="gf-hydro-metrics">
        <Metric
          label="Intersecting basins"
          value={formatHydrologyNumber(
            level.basin_count,
          )}
        />

        <Metric
          label="Dominant basin ID"
          value={
            level.dominant_basin_id ??
            "Unavailable"
          }
        />

        <Metric
          label="Dominant sub-basin area"
          value={formatHydrologyNumber(
            dominant?.sub_basin_area_km2,
            "km²",
          )}
        />

        <Metric
          label="Dominant upstream area"
          value={formatHydrologyNumber(
            dominant?.upstream_area_km2,
            "km²",
          )}
        />

        <Metric
          label="Uncovered field area"
          value={formatHydrologyNumber(
            level.uncovered_field_area_m2,
            "m²",
          )}
        />

        <Metric
          label="Overlapping basin area"
          value={formatHydrologyNumber(
            level.overlapping_basin_area_m2,
            "m²",
          )}
        />
      </div>

      {level.basins.map((basin) => (
        <BasinDetails
          key={`${basin.dataset_id}-${basin.basin_id}`}
          basin={basin}
        />
      ))}

      {level.basins.length === 0 && (
        <p className="gf-hydro-muted">
          No basin details are available for this
          field at this level.
        </p>
      )}
    </article>
  );
}


function DatasetProvenance({
  dataset,
}: {
  dataset: HydrologicalDataset;
}) {
  return (
    <details className="gf-hydro-dataset">
      <summary>
        {dataset.dataset_name}
        {" "}
        {dataset.dataset_version}
        {" - Level "}
        {dataset.basin_level}
      </summary>

      <div className="gf-hydro-metrics">
        <Metric
          label="Region"
          value={dataset.region}
        />

        <Metric
          label="Validated features"
          value={formatHydrologyNumber(
            dataset.actual_feature_count,
          )}
        />

        <Metric
          label="Repaired source features"
          value={formatHydrologyNumber(
            dataset.repaired_feature_count,
          )}
        />

        <Metric
          label="Licence reviewed"
          value={formatHydrologyDate(
            dataset.license_checked_at,
          )}
        />
      </div>

      <p>
        <strong>Licence: </strong>
        {dataset.license_name}
      </p>

      <p>
        <strong>Validation: </strong>
        {dataset.validation_status}
      </p>

      <p>
        <strong>Archive: </strong>
        {dataset.archive_filename}
      </p>

      <p className="gf-hydro-hash">
        <strong>Archive SHA-256: </strong>
        {dataset.archive_sha256}
      </p>

      {dataset.repair_report_sha256 && (
        <p className="gf-hydro-hash">
          <strong>Repair audit SHA-256: </strong>
          {dataset.repair_report_sha256}
        </p>
      )}

      <p className="gf-hydro-muted">
        {dataset.attribution}
      </p>

      <a
        href="https://www.hydrosheds.org/products/hydrobasins"
        target="_blank"
        rel="noopener noreferrer"
      >
        HydroBASINS source documentation
      </a>

      {" | "}

      <a
        href="https://data.hydrosheds.org/file/technical-documentation/HydroSHEDS_TechDoc_v1_4.pdf"
        target="_blank"
        rel="noopener noreferrer"
      >
        Licence and required attribution
      </a>
    </details>
  );
}


export function HydrologyIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: HydrologyTarget) {
  const [refreshVersion, setRefreshVersion] =
    useState(0);

  const [state, setState] =
    useState<RequestState | null>(null);

  const requestKey = JSON.stringify([
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    refreshVersion,
  ]);

  useEffect(() => {
    const controller = new AbortController();

    const target: HydrologyTarget = {
      farmId,
      fieldId,
      boundaryId,
      boundaryVersion,
    };

    void getHydrology(
      target,
      controller.signal,
    )
      .then((data) => {
        if (controller.signal.aborted) {
          return;
        }

        if (!matchesHydrologyTarget(data, target)) {
          throw new Error(
            "Hydrological boundary mismatch.",
          );
        }

        setState({
          key: requestKey,
          status: "success",
          data,
        });
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({
            key: requestKey,
            status: "error",
            message:
              "Unable to load watershed information. " +
              "Please refresh and try again.",
          });
        }
      });

    return () => {
      controller.abort();
    };
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    requestKey,
  ]);

  // Hide stale responses immediately when a field,
  // boundary version or refresh request changes.

  const current =
    state?.key === requestKey
      ? state
      : null;

  const loading = current === null;

  const data =
    current?.status === "success"
      ? current.data
      : null;

  const message = data
    ? hydrologyStatusMessage(data.status)
    : null;

  return (
    <section
      className="gf-hydro-panel"
      aria-label="Hydrological Intelligence"
      aria-busy={loading}
    >
      <header className="gf-hydro-header">
        <div className="gf-hydro-heading">
          <div className="gf-hydro-icon">
            <Droplets
              size={22}
              aria-hidden="true"
            />
          </div>

          <div>
            <h3>Hydrological Intelligence</h3>

            <p>
              HydroBASINS - field watershed context
            </p>
          </div>
        </div>

        <button
          type="button"
          className="gf-hydro-button"
          disabled={loading}
          onClick={() =>
            setRefreshVersion(
              (version) => version + 1,
            )
          }
        >
          <RefreshCw
            size={15}
            aria-hidden="true"
          />

          Refresh watershed data
        </button>
      </header>

      {loading && (
        <div
          className="gf-hydro-section"
          role="status"
        >
          Resolving the registered field against
          approved watershed boundaries...
        </div>
      )}

      {current?.status === "error" && (
        <div
          className="gf-hydro-warning"
          role="alert"
        >
          <AlertTriangle
            size={18}
            aria-hidden="true"
          />

          <p>{current.message}</p>
        </div>
      )}

      {data && (
        <>
          <div className="gf-hydro-result">
            <strong
              className="gf-hydro-status"
              data-status={data.status}
            >
              {hydrologyStatusLabel(data.status)}
            </strong>

            <span className="gf-hydro-muted">
              Boundary version {data.boundary_version}
            </span>
          </div>

          {message && (
            <div
              className="gf-hydro-warning"
              role="status"
            >
              <Info
                size={18}
                aria-hidden="true"
              />

              <p>{message}</p>
            </div>
          )}

          <div className="gf-hydro-metrics">
            <Metric
              label="Analyzed field area"
              value={formatHydrologyNumber(
                data.field_area_hectares,
                "ha",
              )}
            />

            <Metric
              label="Dataset region"
              value={data.region}
            />

            <Metric
              label="Area calculation CRS"
              value={data.area_crs}
            />
          </div>

          <div className="gf-hydro-level-grid">
            {data.levels.map((level) => (
              <LevelCard
                key={level.level}
                level={level}
              />
            ))}
          </div>

          <section className="gf-hydro-section">
            <h4>Watershed hierarchy</h4>

            {data.hierarchy.length === 0 && (
              <p>
                No verified parent-child relationship
                is available for this field.
              </p>
            )}

            {data.hierarchy.map((item) => (
              <div
                key={item.child_basin_id}
                className="gf-hydro-hierarchy"
              >
                <div className="gf-hydro-node">
                  <span>Level 6 parent basin</span>

                  <strong>
                    {item.parent_basin_id ??
                      "Not resolved"}
                  </strong>

                  <small>
                    Expected Pfafstetter code:{" "}
                    {item.expected_parent_pfaf_id}
                  </small>
                </div>

                <ArrowDown
                  size={20}
                  aria-hidden="true"
                />

                <div className="gf-hydro-node">
                  <span>Level 8 child basin</span>

                  <strong>
                    {item.child_basin_id}
                  </strong>

                  <small>
                    Pfafstetter code:{" "}
                    {item.child_pfaf_id}
                  </small>
                </div>

                <div
                  className="gf-hydro-hierarchy-status"
                  data-verified={
                    item.status === "verified"
                  }
                >
                  {item.status === "verified"
                    ? (
                      <CheckCircle2
                        size={16}
                        aria-hidden="true"
                      />
                    )
                    : (
                      <AlertTriangle
                        size={16}
                        aria-hidden="true"
                      />
                    )}

                  Hierarchy: {item.status}
                </div>
              </div>
            ))}
          </section>

          <section className="gf-hydro-section">
            <h4>Data quality and interpretation</h4>

            <ul className="gf-hydro-limitations">
              {data.interpretation_limitations.map(
                (limitation, index) => (
                  <li key={index}>
                    {limitation}
                  </li>
                ),
              )}
            </ul>

            <details className="gf-hydro-dataset">
              <summary>Processing quality flags</summary>

              <ul className="gf-hydro-limitations">
                {data.quality_flags.map((flag) => (
                  <li key={flag}>
                    {hydrologyQualityLabel(flag)}
                  </li>
                ))}
              </ul>
            </details>
          </section>

          <section className="gf-hydro-section">
            <h4>Dataset provenance</h4>

            {data.dataset_provenance.length === 0 && (
              <p>No approved datasets are available.</p>
            )}

            {data.dataset_provenance.map((dataset) => (
              <DatasetProvenance
                key={dataset.dataset_id}
                dataset={dataset}
              />
            ))}

            <p className="gf-hydro-muted">
              Processing: {data.processing_version}
              {" | "}
              Repository: {data.repository_version}
            </p>

            <p className="gf-hydro-muted">
              Local academic prototype. Watershed
              information is not a measurement of
              irrigation supply or flood risk.
            </p>
          </section>
        </>
      )}
    </section>
  );
}
