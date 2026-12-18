import {
  parseGaezProfile,
  profileCoverage,
  profileSuitability,
} from "./profileAgricultureDisplay";

import { dateText, valueText } from "./profileDisplay";

export function ProfileAgricultureEvidence({
  data,
}: {
  data: Record<string, unknown>;
}) {
  const snapshot = parseGaezProfile(data);

  if (snapshot.kind === "legacy") {
    return (
      <div className="gf-profile-source">
        <strong>Regional agricultural evidence</strong>
        <p className="gf-profile-muted">
          GAEZ evidence was not included in this saved profile version.
          Generate a new version to assess currently stored evidence.
        </p>
      </div>
    );
  }

  if (snapshot.kind === "invalid") {
    return (
      <p className="gf-profile-notice" role="alert">
        Agricultural snapshot data could not be interpreted safely.
        No regional suitability values are displayed.
      </p>
    );
  }

  return (
    <section className="gf-profile-evidence">
      <h4>Regional agricultural evidence</h4>

      <p className="gf-profile-muted">
        FAO / IIASA GAEZ v5 - selected historical evidence
        at this profile cutoff.
      </p>

      <div className="gf-profile-kpis">
        <div>
          <span>Linked observations</span>
          <strong>{snapshot.linked}</strong>
        </div>

        <div>
          <span>Selected scenarios</span>
          <strong>{snapshot.selected}</strong>
        </div>

        <div>
          <span>Reference only</span>
          <strong>{snapshot.referenceOnly}</strong>
        </div>

        <div>
          <span>Superseded acquisitions</span>
          <strong>{snapshot.superseded}</strong>
        </div>
      </div>

      {snapshot.scenarios.length === 0 && (
        <p className="gf-profile-muted">
          No eligible GAEZ crop scenario was selected at this cutoff.
          Missing and excluded evidence remains in the evidence explorer.
        </p>
      )}

      {snapshot.scenarios.map(scenario => {
        const index = profileSuitability(scenario.suitability_index);
        const coverage = profileCoverage(scenario.valid_area_fraction);

        return (
          <article
            className="gf-profile-section"
            key={String(scenario.observation_id)}
          >
            <div className="gf-profile-section-top">
              <h4>Crop code: {valueText(scenario.crop_code)}</h4>

              <span className="gf-profile-status gf-profile-status-partial">
                Quality: {valueText(scenario.quality_status)}
              </span>
            </div>

            <div className="gf-profile-coverage">
              <div>
                <span>Regional suitability index</span>
                <strong>
                  {index === null
                    ? "Unavailable"
                    : `${index.toFixed(2)} / 100`}
                </strong>
              </div>

              {index !== null && (
                <progress
                  max={100}
                  value={index}
                  aria-label="Historical regional suitability index"
                />
              )}
            </div>

            <dl className="gf-profile-metrics">
              <div>
                <dt>Reference period</dt>
                <dd>{valueText(scenario.reference_period)}</dd>
              </div>

              <div>
                <dt>Management</dt>
                <dd>{valueText(scenario.management).replaceAll("_", " ")}</dd>
              </div>

              <div>
                <dt>Climate model</dt>
                <dd>{valueText(scenario.climate_model)}</dd>
              </div>

              <div>
                <dt>Valid coverage</dt>
                <dd>
                  {coverage === null
                    ? "Unavailable"
                    : `${coverage.toFixed(2)}%`}
                </dd>
              </div>

              <div>
                <dt>Valid / native raster cells</dt>
                <dd>
                  {valueText(scenario.valid_cell_count, 0)}
                  {" / "}
                  {valueText(scenario.native_cell_count, 0)}
                </dd>
              </div>

              <div>
                <dt>Eligible acquisitions</dt>
                <dd>{valueText(scenario.eligible_acquisition_count, 0)}</dd>
              </div>
            </dl>

            <details>
              <summary>Selected evidence provenance</summary>

              <div className="gf-profile-source">
                <p>Source: {valueText(scenario.source_code)}</p>

                <p>
                  Dataset version: {valueText(scenario.dataset_version)}
                </p>

                <p>
                  Native resolution:
                  {" "}{valueText(scenario.native_spatial_resolution)}
                </p>

                <p>Available at: {dateText(scenario.available_at)}</p>

                <p>Licence: {valueText(scenario.license_identifier)}</p>

                <p>Observation: {valueText(scenario.observation_id)}</p>

                <p>Acquisition: {valueText(scenario.acquisition_id)}</p>

                <p>
                  Manifest SHA-256:
                  {" "}<code>{valueText(scenario.payload_sha256)}</code>
                </p>

                <p>Source generation pinning: Preserved</p>

                <p>
                  Full source raster checksum:
                  {" "}{scenario.full_source_checksum_verified === true
                    ? "Verified"
                    : "Not verified"}
                </p>

                <p>{valueText(scenario.attribution)}</p>
              </div>
            </details>
          </article>
        );
      })}

      <p className="gf-profile-notice">
        Historical regional model evidence, not a crop recommendation,
        direct field measurement or yield prediction.
        Decision readiness has not been assessed.
      </p>
    </section>
  );
}
