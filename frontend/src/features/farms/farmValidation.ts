import type {
  Farm,
  FarmPayload,
} from "../../api/farms";

export function validateFarmName(
  name: string
): string | undefined {
  if (!name.trim()) {
    return "Please enter a farm name.";
  }

  return undefined;
}

export function buildFarmPayload(
  name: string,
  description: string
): FarmPayload {
  const error = validateFarmName(name);

  if (error) {
    throw new Error(error);
  }

  return {
    name: name.trim(),

    description:
      description.trim() || null,
  };
}

export function filterFarms(
  farms: Farm[],
  search: string
): Farm[] {
  const query =
    search.trim().toLowerCase();

  if (!query) {
    return farms;
  }

  return farms.filter((farm) => {
    const name =
      farm.name.toLowerCase();

    const description =
      farm.description?.toLowerCase() ?? "";

    return (
      name.includes(query) ||
      description.includes(query)
    );
  });
}