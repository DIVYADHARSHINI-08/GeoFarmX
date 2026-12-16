import type {
  Field,
  FieldPayload,
} from "../../api/fields";

export function validateFieldName(
  name: string
): string | undefined {
  if (!name.trim()) {
    return "Please enter a field name.";
  }

  return undefined;
}

export function buildFieldPayload(
  name: string,
  description: string
): FieldPayload {
  const error = validateFieldName(name);

  if (error) {
    throw new Error(error);
  }

  return {
    name: name.trim(),

    description:
      description.trim() || null,
  };
}

export function filterFields<
  T extends { field: Field }
>(
  records: T[],
  search: string
): T[] {
  const query =
    search.trim().toLowerCase();

  if (!query) {
    return records;
  }

  return records.filter(({ field }) => {
    const name =
      field.name.toLowerCase();

    const description =
      field.description?.toLowerCase() ?? "";

    return (
      name.includes(query) ||
      description.includes(query)
    );
  });
}

