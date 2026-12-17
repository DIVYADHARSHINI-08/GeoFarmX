import {
  useEffect,
  useState,
} from "react";

import {
  MapPin,
  LocateFixed,
  Globe2,
  Maximize,
  RefreshCw,
  Info,
} from "lucide-react";

import { Button } from "../../components/ui/Button";

import {
  getFieldLocation,
} from "../../api/location";

import type {
  LocationResponse,
} from "../../api/location";

import {
  formatCoordinate,
  formatSpatialNumber,
  areaToHectares,
  displayOptionalText,
  describeAdministrativeStatus,
} from "./locationDisplay";

import "../../styles/location-intelligence.css";


interface LocationIntelligencePanelProps {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
}


type LocationState =
  | {
      status: "loading";
    }
  | {
      status: "success";
      data: LocationResponse;
    }
  | {
      status: "error";
      message: string;
    };


export function LocationIntelligencePanel({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
}: LocationIntelligencePanelProps) {
  const [state, setState] =
    useState<LocationState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);


  useEffect(() => {
    const controller = new AbortController();

    async function loadLocation() {
      try {
        const result = await getFieldLocation(
          farmId,
          fieldId,
          boundaryVersion,
          controller.signal,
        );

        if (
          result.farm_id !== farmId ||
          result.field_id !== fieldId ||
          result.boundary_id !== boundaryId ||
          result.boundary_version !== boundaryVersion
        ) {
          throw new Error(
            "Location response does not match the selected boundary.",
          );
        }

        if (!controller.signal.aborted) {
          setState({
            status: "success",
            data: result,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({
            status: "error",
            message:
              "Unable to retrieve location intelligence. Please refresh and try again.",
          });
        }
      }
    }

    void loadLocation();

    return () => {
      controller.abort();
    };
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    requestVersion,
  ]);


  function refreshLocation() {
    setState({
      status: "loading",
    });

    setRequestVersion(
      (current) => current + 1,
    );
  }


  const data =
    state.status === "success"
      ? state.data
      : null;

  const administrativeContext =
    data?.administrative_context;

  const region =
    administrativeContext?.region;

  const administrativeStatus =
    administrativeContext
      ? describeAdministrativeStatus(
          administrativeContext.status,
        )
      : null;


  return (
    <section className="gf-location-panel">

      {/* Header */}

      <header className="gf-location-header">
        <div className="gf-location-heading">
          <div className="gf-location-heading-icon">
            <MapPin size={22} />
          </div>

          <div>
            <h2>Location Intelligence</h2>

            <p>
              Spatial characteristics and
              geographical context of the
              registered field.
            </p>
          </div>
        </div>

        <div className="gf-location-header-actions">

          <span className="gf-location-version">
            Boundary v{boundaryVersion}
          </span>

          <Button
            variant="secondary"
            size="sm"
            disabled={state.status === "loading"}
            onClick={refreshLocation}
          >
            <RefreshCw size={15} />

            {state.status === "loading"
              ? "Loading..."
              : "Refresh"}
          </Button>

        </div>
      </header>


      {/* Loading */}

      {state.status === "loading" && (
        <div
          className="gf-location-message"
          role="status"
        >
          Calculating field location intelligence...
        </div>
      )}


      {/* Error */}

      {state.status === "error" && (
        <div
          className="gf-location-error"
          role="alert"
        >
          {state.message}
        </div>
      )}


      {/* Spatial intelligence */}

      {data && (
        <>

          <div className="gf-location-grid">

            <article className="gf-location-metric">

              <MapPin size={19} />

              <span>Centroid latitude</span>

              <strong>
                {formatCoordinate(
                  data.centroid.latitude,
                )}
              </strong>

            </article>


            <article className="gf-location-metric">

              <MapPin size={19} />

              <span>Centroid longitude</span>

              <strong>
                {formatCoordinate(
                  data.centroid.longitude,
                )}
              </strong>

            </article>


            <article className="gf-location-metric">

              <Maximize size={19} />

              <span>Field area</span>

              <strong>
                {formatSpatialNumber(
                  areaToHectares(data.area_m2),
                  4,
                )} ha
              </strong>

            </article>


            <article className="gf-location-metric">

              <Globe2 size={19} />

              <span>Coordinate reference system</span>

              <strong>
                EPSG:{data.srid}
              </strong>

            </article>

          </div>


          {/* Representative point */}

          <article className="gf-location-card">

            <h3>
              <LocateFixed size={19} />

              Representative point
            </h3>

            <p>
              A spatial point within the registered
              field boundary.
            </p>

            <dl className="gf-location-details">

              <div>
                <dt>Latitude</dt>

                <dd>
                  {formatCoordinate(
                    data.representative_point.latitude,
                  )}
                </dd>
              </div>

              <div>
                <dt>Longitude</dt>

                <dd>
                  {formatCoordinate(
                    data.representative_point.longitude,
                  )}
                </dd>
              </div>

            </dl>

          </article>


          {/* Bounding box */}

          <article className="gf-location-card">

            <h3>
              <Maximize size={19} />

              Spatial bounding box
            </h3>

            <p>
              Geographical extent enclosing the
              registered field geometry.
            </p>

            <dl className="gf-location-details">

              <div>
                <dt>West</dt>

                <dd>
                  {formatCoordinate(
                    data.bounding_box.west,
                  )}
                </dd>
              </div>

              <div>
                <dt>South</dt>

                <dd>
                  {formatCoordinate(
                    data.bounding_box.south,
                  )}
                </dd>
              </div>

              <div>
                <dt>East</dt>

                <dd>
                  {formatCoordinate(
                    data.bounding_box.east,
                  )}
                </dd>
              </div>

              <div>
                <dt>North</dt>

                <dd>
                  {formatCoordinate(
                    data.bounding_box.north,
                  )}
                </dd>
              </div>

            </dl>

          </article>


          {/* Administrative context */}

          {administrativeContext &&
            administrativeStatus && (

              <article className="gf-location-card">

                <div className="gf-location-card-header">

                  <h3>
                    <Globe2 size={19} />

                    Administrative context
                  </h3>

                  <span
                    className={
                      `gf-location-status gf-location-status--${administrativeStatus.tone}`
                    }
                  >
                    {administrativeStatus.label}
                  </span>

                </div>

                <p>
                  {administrativeStatus.description}
                </p>

                <dl className="gf-location-details">

                  <div>
                    <dt>Country</dt>

                    <dd>
                      {displayOptionalText(
                        region?.country,
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>Country code</dt>

                    <dd>
                      {displayOptionalText(
                        region?.country_code,
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>State</dt>

                    <dd>
                      {displayOptionalText(
                        region?.state,
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>District</dt>

                    <dd>
                      {displayOptionalText(
                        region?.district,
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>Administrative candidates</dt>

                    <dd>
                      {administrativeContext.candidate_count}
                    </dd>
                  </div>

                  <div>
                    <dt>Data source</dt>

                    <dd>
                      {displayOptionalText(
                        region?.source ??
                        administrativeContext.source,
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>Resolution method</dt>

                    <dd>
                      {displayOptionalText(
                        administrativeContext.method,
                      ).replace(/_/g, " ")}
                    </dd>
                  </div>

                </dl>

              </article>
            )}


          {/* Data limitation */}

          <div className="gf-location-notice">

            <Info size={18} />

            <p>
              Spatial values are derived from the
              registered field boundary. Administrative
              information depends on the availability
              and quality of the configured datasets.
              Displayed coordinate precision does not
              establish survey accuracy.
            </p>

          </div>

        </>
      )}

    </section>
  );
}