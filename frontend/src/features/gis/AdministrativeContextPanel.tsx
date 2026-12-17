import { Globe2 } from "lucide-react";

import type {
  AdministrativeContext,
  AdministrativeLevelSource,
} from "../../api/location";

import {
  describeAdministrativeStatus,
  displayOptionalText,
} from "./locationDisplay";

import {
  describeAdministrativeLevel,
  describeAdministrativeReason,
  getSafeSourceUrl,
} from "./administrativeDisplay";


interface AdministrativeContextPanelProps {
  context: AdministrativeContext;
}


interface DetailProps {
  label: string;
  value: string | number;
}


function Detail({
  label,
  value,
}: DetailProps) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}


function SourceLink({
  value,
}: {
  value: string | null | undefined;
}) {
  const url = getSafeSourceUrl(value);

  if (!url) {
    return null;
  }

  return (
    <a
      className="gf-provenance-link"
      href={url}
      target="_blank"
      rel="noopener noreferrer"
    >
      View source documentation
    </a>
  );
}


function LevelProvenance({
  source,
}: {
  source: AdministrativeLevelSource;
}) {
  return (
    <details className="gf-provenance-item">

      <summary>
        <span>
          {describeAdministrativeLevel(
            source.admin_level,
          )}
        </span>

        <span className="gf-provenance-provider">
          {source.provider}
        </span>
      </summary>

      <dl className="gf-location-details">

        <Detail
          label="Provider"
          value={source.provider}
        />

        <Detail
          label="Dataset"
          value={source.dataset_name}
        />

        <Detail
          label="Version"
          value={source.version}
        />

        <Detail
          label="Licence"
          value={source.license}
        />

        <Detail
          label="Feature code"
          value={source.feature_code}
        />

        <Detail
          label="Evidence"
          value={
            source.is_synthetic
              ? "Synthetic test data"
              : "Administrative dataset"
          }
        />

        <Detail
          label="Dataset ID"
          value={source.dataset_id}
        />

        <Detail
          label="Source ID"
          value={source.source_id}
        />

        <Detail
          label="Boundary ID"
          value={source.boundary_id}
        />

        <Detail
          label="SHA-256 checksum"
          value={source.sha256}
        />

      </dl>

      <SourceLink value={source.source_url} />

    </details>
  );
}


export function AdministrativeContextPanel({
  context,
}: AdministrativeContextPanelProps) {

  const status = describeAdministrativeStatus(
    context.status,
  );

  const region = context.region;

  const reason = describeAdministrativeReason(
    context.reason,
  );

  const levelSources = [
    ...(context.level_sources ?? []),
  ].sort(
    (first, second) =>
      first.admin_level - second.admin_level,
  );

  const isSynthetic =
    context.source?.is_synthetic === true ||
    levelSources.some(
      (source) => source.is_synthetic,
    );

  const isPartial =
    context.status !== "resolved" &&
    context.resolved_level !== null &&
    context.resolved_level !== undefined;


  return (
    <article className="gf-location-card">

      <div className="gf-location-card-header">

        <h3>
          <Globe2 size={19} />
          Administrative context
        </h3>

        <span
          className={
            `gf-location-status gf-location-status--${status.tone}`
          }
        >
          {status.label}
        </span>

      </div>


      <p>{reason ?? status.description}</p>


      {isSynthetic && (
        <div className="gf-admin-warning" role="status">
          Synthetic test data. This information
          must not be treated as verified real-world
          administrative information.
        </div>
      )}


      {isPartial && (
        <div className="gf-admin-warning">
          Partial administrative resolution.
          Only the confirmed administrative
          levels are available.
        </div>
      )}


      <dl className="gf-location-details">

        <Detail
          label="Country"
          value={displayOptionalText(region?.country)}
        />

        <Detail
          label="Country code"
          value={displayOptionalText(
            region?.country_code,
          )}
        />

        <Detail
          label="State"
          value={displayOptionalText(region?.state)}
        />

        <Detail
          label="District"
          value={displayOptionalText(region?.district)}
        />

        <Detail
          label="Confirmed level"
          value={
            describeAdministrativeLevel(
              context.resolved_level,
            )
          }
        />

        <Detail
          label="Candidate count at decision level"
          value={context.candidate_count}
        />

        <Detail
          label="Resolution method"
          value="Whole field coverage"
        />

        <Detail
          label="Data provider"
          value={displayOptionalText(
            context.source?.provider,
          )}
        />

      </dl>


      {levelSources.length > 0 && (

        <section className="gf-provenance-section">

          <h4>Administrative data provenance</h4>

          <p>
            Source information for each confirmed
            administrative boundary.
          </p>

          {levelSources.map((source) => (
            <LevelProvenance
              key={
                `${source.admin_level}-${source.boundary_id}`
              }
              source={source}
            />
          ))}

        </section>
      )}


      {levelSources.length === 0 &&
        context.source && (

          <section className="gf-provenance-section">

            <h4>Dataset provenance</h4>

            <dl className="gf-location-details">

              <Detail
                label="Provider"
                value={context.source.provider}
              />

              <Detail
                label="Dataset"
                value={context.source.dataset_name}
              />

              <Detail
                label="Version"
                value={context.source.version}
              />

              <Detail
                label="Licence"
                value={context.source.license}
              />

            </dl>

            <SourceLink
              value={context.source.source_url}
            />

          </section>
        )}

    </article>
  );
}