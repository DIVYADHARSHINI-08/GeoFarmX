import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import {
  createFarm,
  getFarm,
  updateFarm,
  deactivateFarm,
} from "../../api/farms";

import type {
  Farm,
} from "../../api/farms";

import { apiClient } from "../../api/client";

import {
  buildFarmPayload,
  filterFarms,
  validateFarmName,
} from "./farmValidation";

const farm: Farm = {
  id: "farm-1",
  owner_id: "user-1",
  name: "Green Valley Farm",
  description: "Rice cultivation",
  is_active: true,
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Farm validation and search", () => {
  test("rejects an empty farm name", () => {
    expect(
      validateFarmName("   ")
    ).toBeDefined();
  });

  test("normalizes farm registration information", () => {
    expect(
      buildFarmPayload(
        " Green Valley Farm ",
        "   "
      )
    ).toEqual({
      name: "Green Valley Farm",
      description: null,
    });
  });

  test("searches farm names and descriptions", () => {
    expect(
      filterFarms([farm], "GREEN")
    ).toEqual([farm]);

    expect(
      filterFarms([farm], "rice")
    ).toEqual([farm]);

    expect(
      filterFarms([farm], "unknown")
    ).toEqual([]);
  });

  test("returns all farms for an empty search", () => {
    expect(
      filterFarms([farm], "")
    ).toEqual([farm]);
  });
});

describe("Farm API operations", () => {
  test("retrieves an individual farm", async () => {
    const get = vi.spyOn(
      apiClient,
      "get"
    ).mockResolvedValue({
      data: farm,
    });

    const result =
      await getFarm(farm.id);

    expect(get).toHaveBeenCalledWith(
      "/farms/farm-1",
      { signal: undefined }
    );

    expect(result.id).toBe(farm.id);
  });

  test("creates a farm", async () => {
    const payload = {
      name: farm.name,
      description: farm.description,
    };

    const post = vi.spyOn(
      apiClient,
      "post"
    ).mockResolvedValue({
      data: farm,
    });

    const result =
      await createFarm(payload);

    expect(post).toHaveBeenCalledWith(
      "/farms",
      payload
    );

    expect(result.name).toBe(farm.name);
  });

  test("updates a farm", async () => {
    const payload = {
      name: "Updated Farm",
      description: "Updated description",
    };

    const patch = vi.spyOn(
      apiClient,
      "patch"
    ).mockResolvedValue({
      data: {
        ...farm,
        ...payload,
      },
    });

    const result = await updateFarm(
      farm.id,
      payload
    );

    expect(patch).toHaveBeenCalledWith(
      "/farms/farm-1",
      payload
    );

    expect(result.name).toBe(
      "Updated Farm"
    );
  });

  test("deactivates a farm", async () => {
    const remove = vi.spyOn(
      apiClient,
      "delete"
    ).mockResolvedValue({
      status: 204,
    });

    await deactivateFarm(farm.id);

    expect(remove).toHaveBeenCalledWith(
      "/farms/farm-1"
    );
  });
});