import {
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  ImageOverlay,
  MapContainer,
  TileLayer,
  useMap,
} from "react-leaflet";

import type {
  LatLngBoundsExpression,
} from "leaflet";

import {
  AlertCircle,
  Crosshair,
  Layers,
  RefreshCw,
} from "lucide-react";

import {
  getSatelliteNDVIMap,
} from "../../api/satellite";

import type {
  SatelliteNDVIMapResponse,
} from "../../api/satellite";

import {
  createVerifiedNDVIImage,
  validateNDVIMap,
} from "./satelliteMapDisplay";

import {
  formatSatelliteTime,
} from "./satelliteDisplay";

import "leaflet/dist/leaflet.css";

import "../../styles/satellite-ndvi-map.css";


interface SatelliteNDVIMapProps {
  farmId: string;
  fieldId: string;
  boundaryId: string;
  boundaryVersion: number;
  acquisitionId: string;
  manifestSha256: string | null;
}

type MapState =
  | {
      status: "loading";
    }
  | {
      status: "error";
    }
  | {
      status: "ready";
      data: SatelliteNDVIMapResponse;
      imageUrl: string;
    };

interface FitFieldProps {
  bounds: LatLngBoundsExpression;
  revision: number;
}

function FitField({
  bounds,
  revision,
}: FitFieldProps) {
  const map = useMap();

  useEffect(() => {
    map.fitBounds(bounds, {
      padding: [24, 24],
      maxZoom: 18,
    });
  }, [map, bounds, revision]);

  return null;
}

interface VegetationMapProps {
  data: SatelliteNDVIMapResponse;
  imageUrl: string;
}

function VegetationMap({
  data,
  imageUrl,
}: VegetationMapProps) {
  const [opacity, setOpacity] =
    useState(0.75);

  const [showOverlay, setShowOverlay] =
    useState(true);

  const [showBasemap, setShowBasemap] =
    useState(true);

  const [fitRevision, setFitRevision] =
    useState(0);

  const bounds = useMemo<
    LatLngBoundsExpression
  >(
    () => [
      [
        data.bounds.south,
        data.bounds.west,
      ],
      [
        data.bounds.north,
        data.bounds.east,
      ],
    ],
    [
      data.bounds.south,
      data.bounds.west,
      data.bounds.north,
      data.bounds.east,
    ],
  );

  return (
    <>

      <div className="gf-ndvi-map-toolbar">

        <label>
          <input
            type="checkbox"
            checked={showOverlay}
            onChange={(event) =>
              setShowOverlay(event.target.checked)
            }
          />
          Show NDVI layer
        </label>

        <label>
          <input
            type="checkbox"
            checked={showBasemap}
            onChange={(event) =>
              setShowBasemap(event.target.checked)
            }
          />
          OpenStreetMap basemap
        </label>

        <button
          type="button"
          className="gf-satellite-button"
          onClick={() =>
            setFitRevision((value) => value + 1)
          }
        >
          <Crosshair size={16} />
          Fit to field
        </button>

      </div>

      <label className="gf-ndvi-opacity">

        <span>
          Overlay opacity:
          {" "}
          {Math.round(opacity * 100)}%
        </span>

        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={Math.round(opacity * 100)}
          disabled={!showOverlay}
          aria-label="NDVI overlay opacity"
          onChange={(event) =>
            setOpacity(
              Number(event.target.value) / 100,
            )
          }
        />

      </label>

      <div className="gf-ndvi-map-container">

        <MapContainer
          bounds={bounds}
          boundsOptions={{
            padding: [24, 24],
            maxZoom: 18,
          }}
          scrollWheelZoom={false}
          maxZoom={19}
          className="gf-ndvi-leaflet"
        >

          {showBasemap && (
            <TileLayer
              url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
              attribution={
                '&copy; <a href="https://www.openstreetmap.org/copyright">' +
                "OpenStreetMap</a> contributors"
              }
              maxZoom={19}
            />
          )}

          {showOverlay && (
            <ImageOverlay
              url={imageUrl}
              bounds={bounds}
              opacity={opacity}
              className="gf-ndvi-image-overlay"
            />
          )}

          <FitField
            bounds={bounds}
            revision={fitRevision}
          />

        </MapContainer>

      </div>

      <div className="gf-ndvi-map-legend">

        <span className="gf-ndvi-legend-title">
          NDVI colour scale
        </span>

        <div className="gf-ndvi-legend-entries">

          {data.legend.map((entry) => (
            <div
              key={entry.minimum}
              className="gf-ndvi-legend-entry"
            >

              <div
                className="gf-ndvi-legend-swatch"
                style={{
                  backgroundColor: entry.color,
                }}
              />

              <small>
                {entry.minimum.toFixed(1)}
                {" to "}
                {entry.maximum.toFixed(1)}
              </small>

            </div>
          ))}

        </div>

      </div>

      <div className="gf-ndvi-map-metadata">

        <span>
          Observation:
          {" "}
          {formatSatelliteTime(data.acquisition_time)}
        </span>

        <span>
          Native resolution:
          {" "}
          {data.native_resolution_m ?? "Unavailable"}
          {" m"}
        </span>

        <span>
          Display raster:
          {" "}
          {data.width} × {data.height} pixels
        </span>

      </div>

      <p className="gf-ndvi-map-attribution">
        {data.attribution}
      </p>

      <p>
        Transparent pixels indicate unavailable or
        excluded imagery. Map colours represent numerical
        NDVI classes, not confirmed disease or crop
        health classifications.
      </p>

      <details>

        <summary>
          Map processing and integrity
        </summary>

        <dl className="gf-satellite-provenance">

          <dt>Satellite scene</dt>
          <dd>{data.scene_id}</dd>

          <dt>Source CRS</dt>
          <dd>{data.source_crs}</dd>

          <dt>Display CRS</dt>
          <dd>{data.display_crs}</dd>

          <dt>Display resampling</dt>
          <dd>{data.resampling}</dd>

          <dt>Visualization version</dt>
          <dd>{data.visualization_version}</dd>

          <dt>Image SHA-256</dt>
          <dd>{data.image_sha256}</dd>

          <dt>Source manifest SHA-256</dt>
          <dd>{data.source_manifest_sha256}</dd>

          <dt>Image integrity</dt>
          <dd>SHA-256 verified</dd>

        </dl>

      </details>

    </>
  );
}

export function SatelliteNDVIMap({
  farmId,
  fieldId,
  boundaryId,
  boundaryVersion,
  acquisitionId,
  manifestSha256,
}: SatelliteNDVIMapProps) {
  const [state, setState] =
    useState<MapState>({
      status: "loading",
    });

  const [revision, setRevision] =
    useState(0);

  useEffect(() => {
    const controller = new AbortController();

    let imageUrl: string | null = null;

    async function loadMap() {
      try {
        const data =
          await getSatelliteNDVIMap(
            farmId,
            fieldId,
            boundaryVersion,
            acquisitionId,
            controller.signal,
          );

        validateNDVIMap(
          data,
          acquisitionId,
          boundaryId,
          manifestSha256,
        );

        const image =
          await createVerifiedNDVIImage(
            data,
          );

        if (controller.signal.aborted) {
          return;
        }

        imageUrl = URL.createObjectURL(
          image,
        );

        setState({
          status: "ready",
          data,
          imageUrl,
        });
      } catch {
        if (!controller.signal.aborted) {
          setState({
            status: "error",
          });
        }
      }
    }

    void loadMap();

    return () => {
      controller.abort();

      if (imageUrl) {
        URL.revokeObjectURL(imageUrl);
      }
    };
  }, [
    farmId,
    fieldId,
    boundaryId,
    boundaryVersion,
    acquisitionId,
    manifestSha256,
    revision,
  ]);

  function reloadMap() {
    setState({
      status: "loading",
    });

    setRevision(
      (value) => value + 1,
    );
  }

  return (
    <article className="gf-satellite-card gf-ndvi-map-card">

      <header className="gf-ndvi-map-heading">

        <div>
          <h3>
            <Layers size={17} />
            {" "}
            NDVI vegetation map
          </h3>

          <p>
            Stored Sentinel-2 raster visualization
          </p>
        </div>

        <button
          type="button"
          className="gf-satellite-button"
          disabled={state.status === "loading"}
          onClick={reloadMap}
        >
          <RefreshCw size={15} />
          Reload map
        </button>

      </header>

      {state.status === "loading" && (
        <p role="status">
          Retrieving and verifying the stored NDVI raster...
        </p>
      )}

      {state.status === "error" && (
        <div
          className="gf-satellite-warning"
          role="alert"
        >
          <AlertCircle size={18} />

          <span>
            Unable to verify or display the NDVI map.
            Select Reload map to retry.
          </span>
        </div>
      )}

      {state.status === "ready" && (
        <VegetationMap
          data={state.data}
          imageUrl={state.imageUrl}
        />
      )}

    </article>
  );
}
