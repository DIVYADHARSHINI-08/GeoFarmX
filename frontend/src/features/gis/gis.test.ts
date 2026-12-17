import {
  describe,
  expect,
  test,
} from "vitest";

import {
  parseBoundaryGeometry,
} from "./geometry";

const validRing = [
  [80.2700, 13.0800],
  [80.2710, 13.0800],
  [80.2710, 13.0810],
  [80.2700, 13.0810],
  [80.2700, 13.0800],
];

describe("GIS boundary geometry", () => {
  test("accepts valid Polygon geometry", () => {
    const geometry = {
      type: "Polygon",
      coordinates: [validRing],
    };

    expect(
      parseBoundaryGeometry(geometry)
    ).toEqual(geometry);
  });

  test("accepts valid MultiPolygon geometry", () => {
    const geometry = {
      type: "MultiPolygon",

      coordinates: [
        [validRing],
      ],
    };

    expect(
      parseBoundaryGeometry(geometry)
    ).toEqual(geometry);
  });

  test("rejects invalid longitude", () => {
    expect(
      parseBoundaryGeometry({
        type: "Polygon",

        coordinates: [[
          [200, 13],
          [201, 13],
          [201, 14],
          [200, 13],
        ]],
      })
    ).toBeNull();
  });

  test("rejects invalid latitude", () => {
    expect(
      parseBoundaryGeometry({
        type: "Polygon",

        coordinates: [[
          [80, 100],
          [81, 100],
          [81, 101],
          [80, 100],
        ]],
      })
    ).toBeNull();
  });

  test("rejects unclosed polygon rings", () => {
    expect(
      parseBoundaryGeometry({
        type: "Polygon",

        coordinates: [[
          [80, 13],
          [81, 13],
          [81, 14],
          [80, 14],
        ]],
      })
    ).toBeNull();
  });

  test("rejects unsupported geometry types", () => {
    expect(
      parseBoundaryGeometry({
        type: "Point",

        coordinates: [80, 13],
      })
    ).toBeNull();
  });

  test("rejects empty and missing geometry", () => {
    expect(
      parseBoundaryGeometry({
        type: "Polygon",
        coordinates: [],
      })
    ).toBeNull();

    expect(
      parseBoundaryGeometry(null)
    ).toBeNull();
  });
});