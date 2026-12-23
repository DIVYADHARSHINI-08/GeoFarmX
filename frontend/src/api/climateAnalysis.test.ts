import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ProfileTarget } from "./profile";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("./client", () => ({ apiClient: mock }));
import { climateAnalysisPath, generateClimateAnalysis, getClimateEvidence, getClimateHistory, getClimateReport } from "./climateAnalysis";

const target: ProfileTarget = { farmId: "farm", fieldId: "field", boundaryId: "boundary", boundaryVersion: 2 };
const path = "/farms/farm/fields/field/location/intelligence/decisions/climate-analysis/runs";

beforeEach(() => {
  mock.get.mockReset();
  mock.post.mockReset();
  mock.get.mockResolvedValue({ data: {} });
  mock.post.mockResolvedValue({ data: {} });
});

describe("Climate analysis API client", () => {
  it("constructs the scoped path", () => expect(climateAnalysisPath(target)).toBe(path));
  it("encodes untrusted path identifiers", () => {
    expect(climateAnalysisPath({ ...target, farmId: "a/b", fieldId: "f?x" })).toContain("farms/a%2Fb/fields/f%3Fx");
  });
  it("retrieves profile-scoped history with pagination", async () => {
    const signal = new AbortController().signal;
    await getClimateHistory(target, "profile", 20, signal);
    expect(mock.get).toHaveBeenCalledWith(path, {
      params: { boundary_version: 2, profile_id: "profile", limit: 20, offset: 20 }, signal,
    });
  });
  it("retrieves report and encodes run ID", async () => {
    await getClimateReport(target, "run/one");
    expect(mock.get).toHaveBeenCalledWith(path + "/run%2Fone", {
      params: { boundary_version: 2 }, signal: undefined,
    });
  });
  it("retrieves paginated evidence", async () => {
    await getClimateEvidence(target, "run", 25);
    expect(mock.get).toHaveBeenCalledWith(path + "/run/evidence", {
      params: { boundary_version: 2, limit: 25, offset: 25 }, signal: undefined,
    });
  });
  it("generates only against the selected profile and year", async () => {
    await generateClimateAnalysis(target, "profile", 2025);
    expect(mock.post).toHaveBeenCalledTimes(1);
    expect(mock.post).toHaveBeenCalledWith(path, {
      profile_id: "profile", assessment_year: 2025, generation_confirmed: true,
    }, { params: { boundary_version: 2 }, timeout: 120000 });
  });
  it("never automatically retries an uncertain POST", async () => {
    mock.post.mockRejectedValue(new Error("Response unavailable"));
    await expect(generateClimateAnalysis(target, "profile", 2025)).rejects.toThrow();
    expect(mock.post).toHaveBeenCalledTimes(1);
  });
});
