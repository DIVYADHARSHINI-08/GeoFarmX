import {
  describe,
  expect,
  test,
} from "vitest";

import type {
  SatelliteNDVIMapResponse,
} from "../../api/satellite";

import {
  validateNDVIMap,
  createVerifiedNDVIImage,
} from "./satelliteMapDisplay";

const MANIFEST_SHA256 = "a".repeat(64);

function makeMap(): SatelliteNDVIMapResponse {
  const edges = [
    -1, -0.2, 0, 0.2, 0.4, 0.6, 0.8, 1,
  ];

  return {
    acquisition_id: "acquisition-1",
    field_boundary_id: "boundary-1",
    scene_id: "synthetic-test-scene",
    collection: "sentinel-2-c1-l2a",
    acquisition_time: "2025-02-21T05:26:25Z",
    visualization_version: "ndvi_map_v1",
    image_format: "image/png",
    image_base64: "AAAA",
    image_sha256: "b".repeat(64),
    width: 113,
    height: 114,
    display_crs: "EPSG:3857",
    source_crs: "EPSG:32643",
    native_resolution_m: 10,
    resampling: "nearest",
    bounds: {
      west: 77.49,
      south: 10.49,
      east: 77.51,
      north: 10.51,
    },
    legend: edges.slice(0, -1).map(
      (minimum, index) => ({
        minimum,
        maximum: edges[index + 1],
        color: "#348c4a",
      }),
    ),
    nodata_transparent: true,
    visualization_only: true,
    source_manifest_sha256: MANIFEST_SHA256,
    attribution: "Synthetic test fixture",
  };
}

function validate(map: SatelliteNDVIMapResponse) {
  validateNDVIMap(
    map,
    "acquisition-1",
    "boundary-1",
    MANIFEST_SHA256,
  );
}

describe("NDVI map presentation", () => {

  test("accepts valid NDVI map metadata", () => {
    expect(
      () => validate(makeMap()),
    ).not.toThrow();
  });

  test("rejects mismatched acquisition", () => {
    const map = makeMap();

    map.acquisition_id = "wrong-acquisition";

    expect(() => validate(map)).toThrow();
  });

  test("rejects mismatched field boundary", () => {
    const map = makeMap();

    map.field_boundary_id = "wrong-boundary";

    expect(() => validate(map)).toThrow();
  });

  test("rejects manifest checksum mismatch", () => {
    const map = makeMap();

    map.source_manifest_sha256 = "c".repeat(64);

    expect(() => validate(map)).toThrow();
  });

  test("rejects invalid image checksum", () => {
    const map = makeMap();

    map.image_sha256 = "invalid";

    expect(() => validate(map)).toThrow();
  });

  test("rejects incorrect map CRS", () => {
    const map = makeMap();

    map.display_crs = "EPSG:4326";

    expect(() => validate(map)).toThrow();
  });

  test("rejects invalid geographical bounds", () => {
    const map = makeMap();

    map.bounds.west = 90;

    expect(() => validate(map)).toThrow();
  });

  test("rejects oversized image dimensions", () => {
    const map = makeMap();

    map.width = 5000;

    expect(() => validate(map)).toThrow();
  });

  test("rejects unsupported image format", () => {
    const map = makeMap();

    map.image_format = "image/svg+xml";

    expect(() => validate(map)).toThrow();
  });

  test("rejects invalid colour values", () => {
    const map = makeMap();

    map.legend[0].color = "invalid";

    expect(() => validate(map)).toThrow();
  });

  test("rejects incomplete NDVI colour scale", () => {
    const map = makeMap();

    map.legend[6].maximum = 0.9;

    expect(() => validate(map)).toThrow();
  });

  test("rejects invalid PNG signature", async () => {
    await expect(
      createVerifiedNDVIImage(
        makeMap(),
      ),
    ).rejects.toThrow();
  });

});
