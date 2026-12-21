import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ProfileTarget } from "./profile";

const mock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("./client", () => ({ apiClient: mock }));
import { cropAnalysisPath, generateCropAnalysis, getCropEvidence, getCropHistory, getCropReport } from "./cropAnalysis";

const target: ProfileTarget = { farmId: "farm", fieldId: "field", boundaryId: "boundary", boundaryVersion: 2 };
const path = "/farms/farm/fields/field/location/intelligence/decisions/crop-analysis/runs";

beforeEach(() => {
  mock.get.mockReset();
  mock.post.mockReset();
  mock.get.mockResolvedValue({ data: {} });
  mock.post.mockResolvedValue({ data: {} });
});

describe("Crop analysis API client", () => {
  it("constructs the scoped path", () => expect(cropAnalysisPath(target)).toBe(path));
  it("encodes untrusted path identifiers", () => {
    expect(cropAnalysisPath({ ...target, farmId: "a/b", fieldId: "f?x" })).toContain("farms/a%2Fb/fields/f%3Fx");
  });
  it("retrieves profile-scoped history with pagination", async () => {
    const signal = new AbortController().signal;
    await getCropHistory(target, "profile", 20, signal);
    expect(mock.get).toHaveBeenCalledWith(path, {
      params: { boundary_version: 2, profile_id: "profile", limit: 20, offset: 20 }, signal,
    });
  });
  it("retrieves report and encodes run ID", async () => {
    await getCropReport(target, "run/one");
    expect(mock.get).toHaveBeenCalledWith(path + "/run%2Fone", {
      params: { boundary_version: 2 }, signal: undefined,
    });
  });
  it("retrieves paginated evidence", async () => {
    await getCropEvidence(target, "run", 25);
    expect(mock.get).toHaveBeenCalledWith(path + "/run/evidence", {
      params: { boundary_version: 2, limit: 25, offset: 25 }, signal: undefined,
    });
  });
  it("generates only against the selected profile, crop and year", async () => {
    await generateCropAnalysis(target, "profile", "csv", 2025);
    expect(mock.post).toHaveBeenCalledTimes(1);
    expect(mock.post).toHaveBeenCalledWith(path, {
      profile_id: "profile", crop_code: "csv", assessment_year: 2025, generation_confirmed: true,
    }, { params: { boundary_version: 2 }, timeout: 120000 });
  });
  it("never automatically retries an uncertain POST", async () => {
    mock.post.mockRejectedValue(new Error("Response unavailable"));
    await expect(generateCropAnalysis(target, "profile", "soy", 2025)).rejects.toThrow();
    expect(mock.post).toHaveBeenCalledTimes(1);
  });
});
