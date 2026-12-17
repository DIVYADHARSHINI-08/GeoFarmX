import {
  useEffect,
  useState,
} from "react";

import type { ReactNode } from "react";

import {
  MapContainer,
  TileLayer,
  GeoJSON,
  ScaleControl,
  useMap,
  useMapEvents,
} from "react-leaflet";

import {
  geoJSON,
} from "leaflet";

import type {
  LatLngTuple,
} from "leaflet";

import {
  LocateFixed,
} from "lucide-react";

import {
  Button,
} from "../../components/ui/Button";

import type {
  BoundaryGeometry,
} from "./geometry";

import "leaflet/dist/leaflet.css";

const DEFAULT_CENTER: LatLngTuple = [
  22.5,
  79.5,
];

const DEFAULT_ZOOM = 5;

interface MapCanvasProps {
  geometry: BoundaryGeometry | null;
  boundaryKey?: string;
  children?: ReactNode;
}

interface MapViewProps {
  geometry: BoundaryGeometry | null;

  focusVersion: number;
}

function MapView({
  geometry,
  focusVersion,
}: MapViewProps) {
  const map = useMap();

  useEffect(() => {
    if (geometry) {
      const bounds =
        geoJSON(geometry).getBounds();

      if (bounds.isValid()) {
        map.fitBounds(bounds, {
          padding: [40, 40],
          maxZoom: 18,
          animate: false,
        });
      }
    } else {
      map.setView(
        DEFAULT_CENTER,
        DEFAULT_ZOOM,
        { animate: false }
      );
    }
  }, [map, geometry, focusVersion]);

  useEffect(() => {
    const observer =
      new ResizeObserver(() => {
        map.invalidateSize({
          pan: false,
        });
      });

    observer.observe(
      map.getContainer()
    );

    return () => {
      observer.disconnect();
    };
  }, [map]);

  return null;
}

interface CoordinateEventsProps {
  onClick: (
    latitude: number,
    longitude: number
  ) => void;
}

function CoordinateEvents({
  onClick,
}: CoordinateEventsProps) {
  useMapEvents({
    click(event) {
      const position =
        event.latlng.wrap();

      onClick(
        position.lat,
        position.lng
      );
    },
  });

  return null;
}

export function MapCanvas({
  geometry,
  boundaryKey,
  children,
}: MapCanvasProps) {
  const [coordinates, setCoordinates] =
    useState<{
      latitude: number;
      longitude: number;
    } | null>(null);

  const [focusVersion, setFocusVersion] =
    useState(0);

  const [tileFailed, setTileFailed] =
    useState(false);

  return (
    <section className="gf-gis-map-panel">
      <div className="gf-gis-map-toolbar">
        <div>
          <h3>Interactive field map</h3>

          <p>
            Click the map to inspect coordinates.
          </p>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={() =>
            setFocusVersion(
              (previous) => previous + 1
            )
          }
        >
          <LocateFixed size={16} />

          {geometry
            ? "Zoom to field"
            : "Reset view"}
        </Button>
      </div>

      {tileFailed && (
        <div
          className="gf-gis-warning"
          role="status"
        >
          Some basemap tiles could not
          be loaded. Check your internet
          connection.
        </div>
      )}

      <MapContainer
        center={DEFAULT_CENTER}
        zoom={DEFAULT_ZOOM}
        maxZoom={19}
        scrollWheelZoom={true}
        className="gf-gis-map"
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          maxZoom={19}
          eventHandlers={{
            tileerror: () =>
              setTileFailed(true),
          }}
        />

        <ScaleControl
          position="bottomleft"
          metric={true}
          imperial={false}
        />

        {geometry && (
          <GeoJSON
            key={
              boundaryKey ??
              "registered-boundary"
            }
            data={geometry}
            interactive={false}
            style={{
              color: "#15803d",
              weight: 3,
              fillColor: "#35d07f",
              fillOpacity: 0.35,
            }}
          />
        )}

        <MapView
          geometry={geometry}
          focusVersion={focusVersion}
        />

        <CoordinateEvents
          onClick={(
            latitude,
            longitude
          ) =>
            setCoordinates({
              latitude,
              longitude,
            })
          }
        />
        {children}
      </MapContainer>

      <div className="gf-gis-coordinate-bar">
        <span>
          Latitude:{" "}
          {coordinates
            ? coordinates.latitude.toFixed(6)
            : "—"}
        </span>

        <span>
          Longitude:{" "}
          {coordinates
            ? coordinates.longitude.toFixed(6)
            : "—"}
        </span>

        <span>WGS 84 · EPSG:4326</span>
      </div>

      <p className="gf-gis-map-note">
        Basemap: OpenStreetMap.{" "}
        <a
          href="https://www.openstreetmap.org/fixthemap"
          target="_blank"
          rel="noreferrer"
        >
          Report a map issue
        </a>
      </p>
    </section>
  );
}