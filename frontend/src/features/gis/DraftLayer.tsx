import {
  Marker,
  Polygon,
  Polyline,
  useMapEvents,
} from "react-leaflet";

import { divIcon } from "leaflet";

import type {
  LatLngTuple,
  Marker as LeafletMarker,
} from "leaflet";

import type { DraftPoint } from "./drawing";

interface DraftLayerProps {
  vertices: DraftPoint[];
  disabled: boolean;
  onAddVertex: (point: DraftPoint) => void;
  onMoveVertex: (
    index: number,
    point: DraftPoint,
  ) => void;
}

const vertexIcon = divIcon({
  className: "gf-drawing-vertex-icon",
  html: '<span class="gf-drawing-vertex"></span>',
  iconSize: [16, 16],
  iconAnchor: [8, 8],
});

export function DraftLayer({
  vertices,
  disabled,
  onAddVertex,
  onMoveVertex,
}: DraftLayerProps) {
  useMapEvents({
    click(event) {
      if (disabled) {
        return;
      }

      const point = event.latlng.wrap();

      onAddVertex({
        latitude: point.lat,
        longitude: point.lng,
      });
    },
  });

  const positions: LatLngTuple[] = vertices.map(
    (vertex) => [
      vertex.latitude,
      vertex.longitude,
    ],
  );

  return (
    <>
      {positions.length >= 3 ? (
        <Polygon
          positions={positions}
          interactive={false}
          pathOptions={{
            color: "#f59e0b",
            weight: 3,
            dashArray: "7 5",
            fillColor: "#f59e0b",
            fillOpacity: 0.25,
          }}
        />
      ) : positions.length === 2 ? (
        <Polyline
          positions={positions}
          interactive={false}
          pathOptions={{
            color: "#f59e0b",
            weight: 3,
            dashArray: "7 5",
          }}
        />
      ) : null}

      {positions.map((position, index) => (
        <Marker
          key={index}
          position={position}
          icon={vertexIcon}
          draggable={!disabled}
          bubblingMouseEvents={false}
          title={`Boundary point ${index + 1}`}
          eventHandlers={{
            dragend(event) {
              if (disabled) {
                return;
              }

              const marker =
                event.target as LeafletMarker;

              const point = marker.getLatLng().wrap();

              onMoveVertex(index, {
                latitude: point.lat,
                longitude: point.lng,
              });
            },
          }}
        />
      ))}
    </>
  );
}