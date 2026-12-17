import type { Polygon } from "geojson";

export interface DraftPoint {
  latitude: number;
  longitude: number;
}

export const MAX_DRAFT_VERTICES = 9999;

export interface DraftValidation {
  geometry: Polygon | null;
  error: string | null;
}

export function validateDraft(
  vertices: readonly DraftPoint[],
): DraftValidation {
  if (vertices.length < 3) {
    return {
      geometry: null,
      error: "At least three boundary points are required.",
    };
  }

  if (vertices.length > MAX_DRAFT_VERTICES) {
    return {
      geometry: null,
      error: "The boundary contains too many points.",
    };
  }

  const coordinates: [number, number][] = [];
  const uniquePoints = new Set<string>();

  for (const vertex of vertices) {
    const { latitude, longitude } = vertex;

    if (
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      latitude <= -90 ||
      latitude >= 90 ||
      longitude < -180 ||
      longitude > 180
    ) {
      return {
        geometry: null,
        error: "The boundary contains invalid coordinates.",
      };
    }

    const key = `${longitude},${latitude}`;

    if (uniquePoints.has(key)) {
      return {
        geometry: null,
        error: "Duplicate boundary points are not allowed.",
      };
    }

    uniquePoints.add(key);

    // GeoJSON uses longitude first, then latitude.
    coordinates.push([longitude, latitude]);
  }

  const first = coordinates[0];

  const ring = [...coordinates, [...first] as [number, number]];

  let twiceArea = 0;

  for (let index = 0; index < ring.length - 1; index++) {
    const current = ring[index];
    const next = ring[index + 1];

    if (Math.abs(current[0] - next[0]) > 180) {
      return {
        geometry: null,
        error: "Boundaries crossing the antimeridian are not supported.",
      };
    }

    const x1 = current[0] - first[0];
    const y1 = current[1] - first[1];

    const x2 = next[0] - first[0];
    const y2 = next[1] - first[1];

    twiceArea += x1 * y2 - x2 * y1;
  }

  if (twiceArea === 0) {
    return {
      geometry: null,
      error: "The boundary must enclose a non-zero area.",
    };
  }

  return {
    geometry: {
      type: "Polygon",
      coordinates: [ring],
    },
    error: null,
  };
}