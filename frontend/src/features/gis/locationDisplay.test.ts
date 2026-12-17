import {
  describe,
  expect,
  it,
} from "vitest";

import {
  formatCoordinate,
  formatSpatialNumber,
  areaToHectares,
  displayOptionalText,
  describeAdministrativeStatus,
} from "./locationDisplay";


describe("Location intelligence formatting", () => {

  it("formats latitude coordinates", () => {
    expect(
      formatCoordinate(13.0805),
    ).toBe("13.080500°");
  });


  it("formats negative longitude coordinates", () => {
    expect(
      formatCoordinate(-80.2705),
    ).toBe("-80.270500°");
  });


  it("handles invalid coordinates", () => {
    expect(
      formatCoordinate(NaN),
    ).toBe("—");

    expect(
      formatCoordinate(undefined),
    ).toBe("—");
  });


  it("formats numerical string values", () => {
    expect(
      formatSpatialNumber("1200.5"),
    ).toBe("1,200.50");
  });


  it("handles missing spatial values", () => {
    expect(
      formatSpatialNumber(null),
    ).toBe("—");

    expect(
      formatSpatialNumber(""),
    ).toBe("—");
  });


  it("converts square metres to hectares", () => {
    expect(
      areaToHectares(10000),
    ).toBe(1);

    expect(
      areaToHectares("25000"),
    ).toBe(2.5);
  });


  it("rejects invalid area values", () => {
    expect(
      areaToHectares(-100),
    ).toBeNull();

    expect(
      areaToHectares("invalid"),
    ).toBeNull();

    expect(
      areaToHectares(""),
    ).toBeNull();
  });


  it("handles missing administrative data", () => {
    expect(
      displayOptionalText(null),
    ).toBe("Not available");

    expect(
      displayOptionalText(""),
    ).toBe("Not available");
  });


  it("formats available administrative data", () => {
    expect(
      displayOptionalText("Tamil Nadu"),
    ).toBe("Tamil Nadu");
  });


  it("identifies resolved administrative context", () => {
    const result =
      describeAdministrativeStatus("resolved");

    expect(result.label).toBe("Resolved");
    expect(result.tone).toBe("success");
  });


  it("identifies unresolved administrative context", () => {
    const result =
      describeAdministrativeStatus("unresolved");

    expect(result.tone).toBe("warning");
  });


  it("identifies ambiguous administrative context", () => {
    const result =
      describeAdministrativeStatus("ambiguous");

    expect(result.label).toBe("Ambiguous");
  });


  it("identifies unconfigured administrative data", () => {
    const result =
      describeAdministrativeStatus("not_configured");

    expect(result.label).toBe("Not configured");
    expect(result.tone).toBe("neutral");
  });

});