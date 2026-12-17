import {
  describe,
  expect,
  it,
} from "vitest";

import {
  describeAdministrativeLevel,
  describeAdministrativeReason,
  getSafeSourceUrl,
} from "./administrativeDisplay";


describe("Administrative hierarchy display", () => {

  it("identifies ADM0", () => {
    expect(
      describeAdministrativeLevel(0),
    ).toBe("ADM0 - Country");
  });

  it("identifies ADM1", () => {
    expect(
      describeAdministrativeLevel(1),
    ).toBe("ADM1 - State");
  });

  it("identifies ADM2", () => {
    expect(
      describeAdministrativeLevel(2),
    ).toBe("ADM2 - District");
  });

  it("handles unconfirmed levels", () => {
    expect(
      describeAdministrativeLevel(null),
    ).toBe("Not confirmed");
  });

  it("explains unavailable datasets", () => {
    expect(
      describeAdministrativeReason(
        "no_eligible_datasets",
      ),
    ).toContain("No approved and active");
  });

  it("explains multiple district candidates", () => {
    expect(
      describeAdministrativeReason(
        "multiple_adm2_candidates",
      ),
    ).toContain("multiple district candidates");
  });

  it("explains restricted district features", () => {
    expect(
      describeAdministrativeReason(
        "restricted_adm2_feature",
      ),
    ).toContain("classification review");
  });

  it("explains hierarchy inconsistencies", () => {
    expect(
      describeAdministrativeReason(
        "dataset_hierarchy_mismatch",
      ),
    ).toContain("inconsistent");
  });

  it("handles unknown reason codes", () => {
    expect(
      describeAdministrativeReason(
        "unknown_reason",
      ),
    ).toContain("additional verification");
  });

  it("handles absent reasons", () => {
    expect(
      describeAdministrativeReason(null),
    ).toBeNull();
  });

  it("accepts valid HTTPS source URLs", () => {
    expect(
      getSafeSourceUrl("https://example.com/data"),
    ).toBe("https://example.com/data");
  });

  it("rejects unsafe source URLs", () => {
    expect(
      getSafeSourceUrl("javascript:alert(1)"),
    ).toBeNull();

    expect(
      getSafeSourceUrl("file:///local/file"),
    ).toBeNull();
  });

  it("rejects invalid source URLs", () => {
    expect(
      getSafeSourceUrl("invalid-url"),
    ).toBeNull();

    expect(
      getSafeSourceUrl(null),
    ).toBeNull();
  });

});