import { apiClient } from "./client";

import {
  normalizeApiError,
} from "./errors";

import {
  fetchCollection,
} from "./farms";

import type {
  CollectionPagination,
} from "./farms";

export interface Field {
  id: string;
  farm_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface FieldBoundary {
  id: string;
  field_id: string;
  version: number;
  area_m2: number | string;
  area_hectares: number | string;
  area_acres: number | string;
  srid: number;
}

const FIELD_PAGINATION:
  CollectionPagination | null = null;

export function listFields(
  farmId: string,
  signal?: AbortSignal
): Promise<Field[]> {
  return fetchCollection<Field>(
    `/farms/${encodeURIComponent(farmId)}/fields`,
    FIELD_PAGINATION,
    signal
  );
}

export async function getLatestBoundary(
  farmId: string,
  fieldId: string,
  signal?: AbortSignal
): Promise<FieldBoundary | null> {
  const farmPath =
    encodeURIComponent(farmId);

  const fieldPath =
    encodeURIComponent(fieldId);

  try {
    const response =
      await apiClient.get<FieldBoundary>(
        `/farms/${farmPath}/fields/${fieldPath}/boundaries/latest`,
        { signal }
      );

    return response.data;
  } catch (error) {
    const apiError =
      normalizeApiError(error);

    if (apiError.status === 404) {
      return null;
    }

    throw apiError;
  }
}