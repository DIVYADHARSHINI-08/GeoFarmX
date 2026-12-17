import type {
  AdministrativeLevel,
} from "../../api/location";


export function describeAdministrativeLevel(
  level: AdministrativeLevel | null | undefined,
): string {
  switch (level) {
    case 0:
      return "ADM0 - Country";

    case 1:
      return "ADM1 - State";

    case 2:
      return "ADM2 - District";

    default:
      return "Not confirmed";
  }
}


export function describeAdministrativeReason(
  reason: string | null | undefined,
): string | null {
  if (!reason) {
    return null;
  }

  const reasons: Record<string, string> = {

    no_eligible_datasets:
      "No approved and active administrative boundary datasets are currently available.",

    outside_available_coverage:
      "The field is outside the available administrative dataset coverage.",

    dataset_eligibility_changed:
      "Administrative dataset availability changed during location resolution. Please refresh.",

    missing_adm0_coverage:
      "Country-level coverage could not be established.",

    missing_adm1_coverage:
      "State-level coverage could not be established.",

    missing_adm2_coverage:
      "District-level coverage could not be established.",

    multiple_adm0_candidates:
      "The field intersects multiple country candidates.",

    multiple_adm1_candidates:
      "The field intersects multiple state candidates.",

    multiple_adm2_candidates:
      "The field intersects multiple district candidates.",

    restricted_adm0_feature:
      "The country boundary is restricted from automatic resolution.",

    restricted_adm1_feature:
      "The state boundary is restricted from automatic resolution.",

    restricted_adm2_feature:
      "The district boundary requires classification review.",

    incomplete_adm0_coverage:
      "The complete field is not covered by a single country boundary.",

    incomplete_adm1_coverage:
      "The complete field is not covered by a single state boundary.",

    incomplete_adm2_coverage:
      "The complete field is not covered by a single district boundary.",

    invalid_country_parent:
      "The country hierarchy could not be verified.",

    adm1_parent_mismatch:
      "The state and country hierarchy could not be verified.",

    adm2_parent_mismatch:
      "The district and state hierarchy could not be verified.",

    dataset_hierarchy_mismatch:
      "The administrative dataset hierarchy is inconsistent.",
  };

  return Object.hasOwn(reasons, reason)
    ? reasons[reason]
    : "Administrative resolution requires additional verification.";
}


export function getSafeSourceUrl(
  value: string | null | undefined,
): string | null {
  if (!value) {
    return null;
  }

  try {
    const url = new URL(value);

    if (
      url.protocol !== "https:" &&
      url.protocol !== "http:"
    ) {
      return null;
    }

    return url.href;
  } catch {
    return null;
  }
}