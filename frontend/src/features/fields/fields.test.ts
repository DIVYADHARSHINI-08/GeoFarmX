import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import {
  apiClient,
} from "../../api/client";

import * as fieldsApi from "../../api/fields";

import type {
  Field,
} from "../../api/fields";

import {
  ApiError,
} from "../../api/errors";

import {
  validateFieldName,
  buildFieldPayload,
  filterFields,
} from "./fieldValidation";

import {
  formatBoundaryArea,
  getFieldOverview,
} from "./fieldService";

const field: Field = {
  id: "field-1",
  farm_id: "farm-1",
  name: "North Field",
  description: "Rice cultivation",
  is_active: true,
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Field validation", () => {
  test("rejects blank field names", () => {
    expect(
      validateFieldName(" ")
    ).toBeDefined();
  });

  test("normalizes field payloads", () => {
    expect(
      buildFieldPayload(
        " North Field ",
        " "
      )
    ).toEqual({
      name: "North Field",
      description: null,
    });
  });

  test("filters fields by name and description", () => {
    const records = [{ field }];

    expect(
      filterFields(records, "north")
    ).toEqual(records);

    expect(
      filterFields(records, "rice")
    ).toEqual(records);

    expect(
      filterFields(records, "unknown")
    ).toEqual([]);
  });
});

describe("Field boundary information", () => {
  test("formats valid and invalid areas", () => {
    expect(
      formatBoundaryArea("2")
    ).toBe("2 ha");

    expect(
      formatBoundaryArea(-1)
    ).toBe("—");

    expect(
      formatBoundaryArea("")
    ).toBe("—");
  });

  test("distinguishes missing boundary from failure", async () => {
    const secondField = {
      ...field,
      id: "field-2",
    };

    vi.spyOn(
      fieldsApi,
      "listFields"
    ).mockResolvedValue([
      field,
      secondField,
    ]);

    vi.spyOn(
      fieldsApi,
      "getLatestBoundary"
    )
      .mockResolvedValueOnce(null)
      .mockRejectedValueOnce(
        new ApiError(
          "Server failure",
          500,
          "SERVER_ERROR"
        )
      );

    const records =
      await getFieldOverview("farm-1");

    expect(
      records[0]?.boundaryStatus
    ).toBe("unmapped");

    expect(
      records[1]?.boundaryStatus
    ).toBe("unavailable");
  });
});

describe("Field API operations", () => {
  test("retrieves an individual field", async () => {
    const get = vi.spyOn(
      apiClient,
      "get"
    ).mockResolvedValue({
      data: field,
    });

    await fieldsApi.getField(
      "farm-1",
      "field-1"
    );

    expect(get).toHaveBeenCalledWith(
      "/farms/farm-1/fields/field-1",
      { signal: undefined }
    );
  });

  test("registers a field", async () => {
    const payload = {
      name: field.name,
      description: field.description,
    };

    const post = vi.spyOn(
      apiClient,
      "post"
    ).mockResolvedValue({
      data: field,
    });

    const result =
      await fieldsApi.createField(
        "farm-1",
        payload
      );

    expect(post).toHaveBeenCalledWith(
      "/farms/farm-1/fields",
      payload
    );

    expect(result.id).toBe(field.id);
  });

  test("updates a field", async () => {
    const payload = {
      name: "Updated North Field",
      description: null,
    };

    const patch = vi.spyOn(
      apiClient,
      "patch"
    ).mockResolvedValue({
      data: {
        ...field,
        ...payload,
      },
    });

    const result =
      await fieldsApi.updateField(
        "farm-1",
        "field-1",
        payload
      );

    expect(patch).toHaveBeenCalledWith(
      "/farms/farm-1/fields/field-1",
      payload
    );

    expect(result.name).toBe(
      payload.name
    );
  });

  test("deactivates a field", async () => {
    const remove = vi.spyOn(
      apiClient,
      "delete"
    ).mockResolvedValue({
      status: 204,
    });

    await fieldsApi.deactivateField(
      "farm-1",
      "field-1"
    );

    expect(remove).toHaveBeenCalledWith(
      "/farms/farm-1/fields/field-1"
    );
  });
});