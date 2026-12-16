import {
  listFields,
  getLatestBoundary,
} from "../../api/fields";

import type {
  Field,
  FieldBoundary,
} from "../../api/fields";

import {
  normalizeApiError,
} from "../../api/errors";

export interface FieldOverview {
  field: Field;

  boundary: FieldBoundary | null;

  boundaryStatus:
    | "mapped"
    | "unmapped"
    | "unavailable";
}

const areaFormatter =
  new Intl.NumberFormat(undefined, {
    maximumFractionDigits: 4,
  });

export function formatBoundaryArea(
  value: number | string
): string {
  const area =
    typeof value === "number"
      ? value
      : value.trim()
        ? Number(value)
        : NaN;

  if (
    !Number.isFinite(area) ||
    area < 0
  ) {
    return "—";
  }

  return `${areaFormatter.format(area)} ha`;
}

export async function getFieldOverview(
  farmId: string,
  signal?: AbortSignal
): Promise<FieldOverview[]> {
  const fields =
    await listFields(farmId, signal);

  const results: FieldOverview[] = [];

  for (
    let index = 0;
    index < fields.length;
    index += 5
  ) {
    const batch =
      fields.slice(index, index + 5);

    const records = await Promise.all(
      batch.map(
        async (
          field
        ): Promise<FieldOverview> => {
          try {
            const boundary =
              await getLatestBoundary(
                farmId,
                field.id,
                signal
              );

            return {
              field,

              boundary,

              boundaryStatus: boundary
                ? "mapped"
                : "unmapped",
            };
          } catch (error) {
            const apiError =
              normalizeApiError(error);

            if (
              signal?.aborted ||
              apiError.status === 401
            ) {
              throw apiError;
            }

            return {
              field,

              boundary: null,

              boundaryStatus: "unavailable",
            };
          }
        }
      )
    );

    results.push(...records);
  }

  return results;
}

