import { describe, expect, it } from "vitest";

import {
  validateDraft,
  MAX_DRAFT_VERTICES,
} from "./drawing";

import type { DraftPoint } from "./drawing";

const validVertices: DraftPoint[] = [
  { latitude: 13.0800, longitude: 80.2700 },
  { latitude: 13.0800, longitude: 80.2710 },
  { latitude: 13.0810, longitude: 80.2710 },
  { latitude: 13.0810, longitude: 80.2700 },
];

describe("Field boundary drawing", () => {
  it("creates a valid GeoJSON polygon", () => {
    const result = validateDraft(validVertices);

    expect(result.error).toBeNull();
    expect(result.geometry?.type).toBe("Polygon");
  });

  it("converts coordinates to longitude latitude order", () => {
    const result = validateDraft(validVertices);

    expect(result.geometry?.coordinates[0][0])
      .toEqual([80.27, 13.08]);
  });

  it("automatically closes the polygon ring", () => {
    const result = validateDraft(validVertices);

    const ring = result.geometry?.coordinates[0];

    expect(ring).toHaveLength(5);
    expect(ring?.[0]).toEqual(ring?.[4]);
  });

  it("rejects fewer than three vertices", () => {
    const result = validateDraft(
      validVertices.slice(0, 2),
    );

    expect(result.geometry).toBeNull();
    expect(result.error).not.toBeNull();
  });

  it("rejects duplicate vertices", () => {
    const result = validateDraft([
      ...validVertices,
      validVertices[0],
    ]);

    expect(result.geometry).toBeNull();
    expect(result.error).toContain("Duplicate");
  });

  it("rejects invalid coordinates", () => {
    const result = validateDraft([
      ...validVertices,
      { latitude: 95, longitude: 80 },
    ]);

    expect(result.geometry).toBeNull();
  });

  it("rejects non-finite coordinates", () => {
    const result = validateDraft([
      ...validVertices,
      { latitude: NaN, longitude: 80 },
    ]);

    expect(result.geometry).toBeNull();
  });

  it("rejects collinear vertices", () => {
    const result = validateDraft([
      { latitude: 13, longitude: 80 },
      { latitude: 13, longitude: 81 },
      { latitude: 13, longitude: 82 },
    ]);

    expect(result.geometry).toBeNull();
    expect(result.error).toContain("non-zero area");
  });

  it("rejects antimeridian crossing", () => {
    const result = validateDraft([
      { latitude: 10, longitude: 179 },
      { latitude: 10, longitude: -179 },
      { latitude: 11, longitude: -179 },
    ]);

    expect(result.geometry).toBeNull();
    expect(result.error).toContain("antimeridian");
  });

  it("rejects excessive vertex counts", () => {
    const vertices = Array.from(
      { length: MAX_DRAFT_VERTICES + 1 },
      (_, index) => ({
        latitude: 10,
        longitude: index / 10000,
      }),
    );

    const result = validateDraft(vertices);

    expect(result.geometry).toBeNull();
    expect(result.error).toContain("too many");
  });
});