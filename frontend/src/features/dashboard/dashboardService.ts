import {
  listFarms,
} from "../../api/farms";

import type {
  Farm,
} from "../../api/farms";

import {
  listFields,
  getLatestBoundary,
} from "../../api/fields";

import type {
  Field,
  FieldBoundary,
} from "../../api/fields";

import { ApiError } from "../../api/errors";

export interface DashboardField {
  field: Field;
  boundary: FieldBoundary | null;
}

export interface DashboardFarm {
  farm: Farm;
  fields: DashboardField[];
}

export interface DashboardData {
  farmCount: number;
  fieldCount: number;
  mappedFieldCount: number;
  totalAreaM2: number;
  totalAreaHectares: number;
  farms: DashboardFarm[];
  loadedAt: string;
}

function parseArea(
  value: number | string
): number {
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
    throw new ApiError(
      "The backend returned an invalid field area.",
      null,
      "INVALID_FIELD_AREA"
    );
  }

  return area;
}

export function buildDashboard(
  farms: DashboardFarm[]
): DashboardData {
  const fields = farms.flatMap(
    (item) => item.fields
  );

  const mappedFields = fields.filter(
    (item) => item.boundary !== null
  );

  const totalAreaM2 =
    mappedFields.reduce(
      (total, item) => {
        if (!item.boundary) {
          return total;
        }

        return total +
          parseArea(item.boundary.area_m2);
      },
      0
    );

  return {
    farmCount: farms.length,

    fieldCount: fields.length,

    mappedFieldCount: mappedFields.length,

    totalAreaM2,

    totalAreaHectares:
      totalAreaM2 / 10000,

    farms,

    loadedAt: new Date().toISOString(),
  };
}

async function mapInBatches<T, R>(
  items: T[],
  batchSize: number,
  callback: (item: T) => Promise<R>
): Promise<R[]> {
  const results: R[] = [];

  for (
    let index = 0;
    index < items.length;
    index += batchSize
  ) {
    const batch = items.slice(
      index,
      index + batchSize
    );

    results.push(
      ...await Promise.all(
        batch.map(callback)
      )
    );
  }

  return results;
}

export async function getDashboardData(
  signal?: AbortSignal
): Promise<DashboardData> {
  const farms =
    await listFarms(signal);

  const farmRecords = await mapInBatches(
    farms,
    5,
    async (farm) => ({
      farm,

      fields: await listFields(
        farm.id,
        signal
      ),
    })
  );

  const allFields = farmRecords.flatMap(
    ({ farm, fields }) =>
      fields.map((field) => ({
        farmId: farm.id,
        field,
      }))
  );

  const boundaryRecords =
    await mapInBatches(
      allFields,
      5,
      async ({ farmId, field }) => ({
        farmId,

        field,

        boundary: await getLatestBoundary(
          farmId,
          field.id,
          signal
        ),
      })
    );

  const groupedFields =
    new Map<string, DashboardField[]>();

  for (const record of boundaryRecords) {
    const existing =
      groupedFields.get(record.farmId) ?? [];

    existing.push({
      field: record.field,
      boundary: record.boundary,
    });

    groupedFields.set(
      record.farmId,
      existing
    );
  }

  const dashboardFarms =
    farms.map((farm) => ({
      farm,

      fields:
        groupedFields.get(farm.id) ?? [],
    }));

  return buildDashboard(dashboardFarms);
}