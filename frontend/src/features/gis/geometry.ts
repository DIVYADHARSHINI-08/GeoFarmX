import type {
  Polygon,
  MultiPolygon,
  Position,
} from "geojson";

export type BoundaryGeometry =
  Polygon | MultiPolygon;

function isValidPosition(
  value: unknown
): value is Position {
  if (
    !Array.isArray(value) ||
    value.length !== 2
  ) {
    return false;
  }

  const longitude = value[0];
  const latitude = value[1];

  return (
    typeof longitude === "number" &&
    typeof latitude === "number" &&
    Number.isFinite(longitude) &&
    Number.isFinite(latitude) &&
    longitude >= -180 &&
    longitude <= 180 &&
    latitude >= -90 &&
    latitude <= 90
  );
}

function isValidRing(
  value: unknown
): value is Position[] {
  if (
    !Array.isArray(value) ||
    value.length < 4 ||
    !value.every(isValidPosition)
  ) {
    return false;
  }

  const first = value[0];

  const last =
    value[value.length - 1];

  return Boolean(
    first &&
    last &&
    first[0] === last[0] &&
    first[1] === last[1]
  );
}

function isValidPolygonCoordinates(
  value: unknown
): value is Position[][] {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.every(isValidRing)
  );
}

export function parseBoundaryGeometry(
  value: unknown
): BoundaryGeometry | null {
  if (
    typeof value !== "object" ||
    value === null ||
    !("type" in value) ||
    !("coordinates" in value)
  ) {
    return null;
  }

  if (
    value.type === "Polygon" &&
    isValidPolygonCoordinates(
      value.coordinates
    )
  ) {
    return {
      type: "Polygon",
      coordinates: value.coordinates,
    };
  }

  if (
    value.type === "MultiPolygon" &&
    Array.isArray(value.coordinates) &&
    value.coordinates.length > 0 &&
    value.coordinates.every(
      isValidPolygonCoordinates
    )
  ) {
    return {
      type: "MultiPolygon",
      coordinates: value.coordinates,
    };
  }

  return null;
}