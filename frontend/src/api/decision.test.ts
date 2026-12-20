import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ProfileTarget } from "./profile";

const mock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}));

vi.mock("./client", () => ({
  apiClient: mock,
}));

import {
  decisionPath,
  generateDecision,
  getDecisionEvidence,
  getDecisionHistory,
  getDecisionReport,
  getDecisionResults,
} from "./decision";

const target: ProfileTarget = {
  farmId: "farm-1",
  fieldId: "field-1",
  boundaryId: "boundary-1",
  boundaryVersion: 2,
};

const path =
  "/farms/farm-1/fields/field-1/location/intelligence/decisions/readiness/runs";

beforeEach(() => {
  mock.get.mockReset();
  mock.post.mockReset();

  mock.get.mockResolvedValue({
    data: {},
  });

  mock.post.mockResolvedValue({
    data: {},
  });
});

describe("GeoDecision API client", () => {

  it("constructs the field-scoped endpoint", () => {
    expect(decisionPath(target)).toBe(path);
  });

  it("encodes path identifiers", () => {
    const endpoint = decisionPath({
      ...target,
      farmId: "farm/other",
    });

    expect(endpoint).toContain("farm%2Fother");
  });

  it("retrieves profile-scoped analysis history", async () => {
    const signal = new AbortController().signal;

    await getDecisionHistory(
      target,
      "profile-1",
      20,
      signal,
    );

    expect(mock.get).toHaveBeenCalledWith(
      path,
      {
        params: {
          boundary_version: 2,
          profile_id: "profile-1",
          limit: 20,
          offset: 20,
        },
        signal,
      },
    );
  });

  it("retrieves a saved readiness report", async () => {
    await getDecisionReport(target, "run-1");

    expect(mock.get).toHaveBeenCalledWith(
      `${path}/run-1`,
      {
        params: { boundary_version: 2 },
        signal: undefined,
      },
    );
  });

  it("retrieves the five readiness results", async () => {
    await getDecisionResults(target, "run-1");

    expect(mock.get).toHaveBeenCalledWith(
      `${path}/run-1/results`,
      {
        params: { boundary_version: 2 },
        signal: undefined,
      },
    );
  });

  it("retrieves paginated result evidence", async () => {
    await getDecisionEvidence(
      target,
      "run-1",
      "result-1",
      25,
    );

    expect(mock.get).toHaveBeenCalledWith(
      `${path}/run-1/results/result-1/evidence`,
      {
        params: {
          boundary_version: 2,
          limit: 25,
          offset: 25,
        },
        signal: undefined,
      },
    );
  });

  it("generates against an explicitly confirmed saved profile", async () => {
    await generateDecision(target, "profile-1");

    expect(mock.post).toHaveBeenCalledTimes(1);

    expect(mock.post).toHaveBeenCalledWith(
      path,
      {
        profile_id: "profile-1",
        generation_confirmed: true,
      },
      {
        params: {
          boundary_version: 2,
        },
        timeout: 120000,
      },
    );
  });

  it("does not automatically retry a failed generation", async () => {
    mock.post.mockRejectedValue(
      new Error("Generation response unavailable"),
    );

    await expect(
      generateDecision(target, "profile-1"),
    ).rejects.toThrow();

    expect(mock.post).toHaveBeenCalledTimes(1);
  });

});
