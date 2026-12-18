import { describe, expect, it } from "vitest";
import { dateText, evidencePercentage, matchesProfileTarget, profileStatusLabel, record, records, valueText } from "./profileDisplay";
import type { ProfileDetail, ProfileTarget } from "../../api/profile";

describe("Unified profile display", () => {
  it("preserves observed zero", () => expect(valueText(0)).toBe("0"));
  it("withholds missing numeric values", () => expect(valueText(null)).toBe("Unavailable"));
  it("rejects nonfinite values", () => expect(valueText(Infinity)).toBe("Unavailable"));
  it("does not call a stale snapshot current", () => expect(profileStatusLabel("stale")).toBe("Stale at cutoff"));
  it("does not assign a percentage to empty evidence", () => expect(evidencePercentage(0, 0)).toBeNull());
  it("validates impossible counts", () => expect(evidencePercentage(11, 10)).toBeNull());
  it("preserves valid percentages", () => expect(evidencePercentage(2, 4)).toBe(50));
  it("withholds invalid dates", () => expect(dateText("invalid")).toBe("Unavailable"));
  it("normalizes optional data", () => expect(record(null)).toEqual({}));
  it("handles an absent list", () => expect(records(null)).toEqual([]));
  const target: ProfileTarget = { farmId: "farm", fieldId: "field", boundaryId: "boundary", boundaryVersion: 1 };
  const profile = { field_boundary_id: "boundary", snapshot_only: true, identity: {
    farm_id: "farm", field_id: "field", field_boundary_id: "boundary", boundary_version: 1,
  } } as ProfileDetail;
  it("accepts matching boundary identity", () => expect(matchesProfileTarget(profile, target)).toBe(true));
  it("rejects another boundary", () => expect(matchesProfileTarget(profile, { ...target, boundaryVersion: 2 })).toBe(false));
  it("rejects another farm", () => expect(matchesProfileTarget(profile, { ...target, farmId: "other" })).toBe(false));
});
