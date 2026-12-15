import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import {
  buildDashboard,
} from "./dashboardService";

import type {
  Farm,
} from "../../api/farms";

import type {
  Field,
  FieldBoundary,
} from "../../api/fields";

import {
  getLatestBoundary,
} from "../../api/fields";

import { apiClient } from "../../api/client";
import { ApiError } from "../../api/errors";

const farm: Farm = {
  id: "farm-1",
  owner_id: "user-1",
  name: "Synthetic Test Farm",
  description: null,
  is_active: true,
};

const field: Field = {
  id: "field-1",
  farm_id: farm.id,
  name: "Test Field",
  description: null,
  is_active: true,
};

const boundary: FieldBoundary = {
  id: "boundary-1",
  field_id: field.id,
  version: 1,
  area_m2: 12500,
  area_hectares: 1.25,
  area_acres: 3.0888,
  srid: 4326,
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Dashboard aggregation", () => {
  test("handles an empty farm collection", () => {
    const result = buildDashboard([]);

    expect(result.farmCount).toBe(0);

    expect(result.fieldCount).toBe(0);

    expect(result.mappedFieldCount).toBe(0);

    expect(result.totalAreaHectares).toBe(0);
  });

  test("handles fields without boundaries", () => {
    const result = buildDashboard([
      {
        farm,
        fields: [
          {
            field,
            boundary: null,
          },
        ],
      },
    ]);

    expect(result.farmCount).toBe(1);

    expect(result.fieldCount).toBe(1);

    expect(result.mappedFieldCount).toBe(0);
  });

  test("calculates combined field area", () => {
    const result = buildDashboard([
      {
        farm,

        fields: [
          {
            field,
            boundary,
          },
          {
            field: {
              ...field,
              id: "field-2",
            },

            boundary: {
              ...boundary,
              id: "boundary-2",
              field_id: "field-2",
              area_m2: "7500",
            },
          },
        ],
      },
    ]);

    expect(result.fieldCount).toBe(2);

    expect(result.mappedFieldCount).toBe(2);

    expect(result.totalAreaM2).toBe(20000);

    expect(result.totalAreaHectares).toBe(2);
  });

  test("rejects invalid field areas", () => {
    expect(() =>
      buildDashboard([
        {
          farm,

          fields: [
            {
              field,

              boundary: {
                ...boundary,
                area_m2: -100,
              },
            },
          ],
        },
      ])
    ).toThrow();
  });
});

describe("Boundary API service", () => {
  test("handles missing boundaries", async () => {
    vi.spyOn(
      apiClient,
      "get"
    ).mockRejectedValue(
      new ApiError(
        "Boundary not found",
        404,
        "NOT_FOUND"
      )
    );

    await expect(
      getLatestBoundary(
        farm.id,
        field.id
      )
    ).resolves.toBeNull();
  });

  test("does not hide server failures", async () => {
    vi.spyOn(
      apiClient,
      "get"
    ).mockRejectedValue(
      new ApiError(
        "Server failure",
        500,
        "SERVER_ERROR"
      )
    );

    await expect(
      getLatestBoundary(
        farm.id,
        field.id
      )
    ).rejects.toMatchObject({
      status: 500,
    });
  });
});