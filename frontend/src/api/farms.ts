import { apiClient } from "./client";
import { ApiError } from "./errors";

export interface Farm {
  id: string;
  owner_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface CollectionPagination {
  offsetParameter: string;
  limitParameter: string;
  pageSize: number;
}

type CollectionResponse<T> =
  T[] | {
    items: T[];
    total?: number;
  };

export async function fetchCollection<
  T extends { id: string }
>(
  path: string,
  pagination: CollectionPagination | null,
  signal?: AbortSignal
): Promise<T[]> {
  const items: T[] = [];

  const seenIds = new Set<string>();

  let offset = 0;

  for (let page = 0; page < 1000; page++) {
    const response =
      await apiClient.get<CollectionResponse<T>>(
        path,
        {
          signal,
          params: pagination
            ? {
                [pagination.offsetParameter]: offset,
                [pagination.limitParameter]:
                  pagination.pageSize,
              }
            : undefined,
        }
      );

    const data = response.data;

    const batch = Array.isArray(data)
      ? data
      : data?.items;

    const total = Array.isArray(data)
      ? undefined
      : data?.total;

    if (!Array.isArray(batch)) {
      throw new ApiError(
        "The API returned an invalid collection.",
        null,
        "INVALID_COLLECTION"
      );
    }

    for (const item of batch) {
      if (seenIds.has(item.id)) {
        throw new ApiError(
          "The API returned duplicate collection records.",
          null,
          "INVALID_PAGINATION"
        );
      }

      seenIds.add(item.id);
      items.push(item);
    }

    if (!pagination) {
      if (
        typeof total === "number" &&
        total > items.length
      ) {
        throw new ApiError(
          "The API requires pagination configuration.",
          null,
          "PAGINATION_REQUIRED"
        );
      }

      return items;
    }

    if (
      typeof total === "number" &&
      items.length >= total
    ) {
      return items;
    }

    if (batch.length === 0) {
      if (
        typeof total === "number" &&
        items.length < total
      ) {
        throw new ApiError(
          "The API returned an incomplete collection.",
          null,
          "INCOMPLETE_COLLECTION"
        );
      }

      return items;
    }

    offset += batch.length;
  }

  throw new ApiError(
    "The collection exceeded the dashboard loading limit.",
    null,
    "PAGINATION_LIMIT"
  );
}

const FARM_PAGINATION:
  CollectionPagination | null = {
    offsetParameter: "offset",
    limitParameter: "limit",
    pageSize: 50,
  };

export function listFarms(
  signal?: AbortSignal
): Promise<Farm[]> {
  return fetchCollection<Farm>(
    "/farms",
    FARM_PAGINATION,
    signal
  );
}

export interface FarmPayload {
  name: string;
  description: string | null;
}

export async function getFarm(
  farmId: string,
  signal?: AbortSignal
): Promise<Farm> {
  const response =
    await apiClient.get<Farm>(
      `/farms/${encodeURIComponent(farmId)}`,
      { signal }
    );

  return response.data;
}

export async function createFarm(
  payload: FarmPayload
): Promise<Farm> {
  const response =
    await apiClient.post<Farm>(
      "/farms",
      payload
    );

  return response.data;
}

export async function updateFarm(
  farmId: string,
  payload: FarmPayload
): Promise<Farm> {
  const response =
    await apiClient.patch<Farm>(
      `/farms/${encodeURIComponent(farmId)}`,
      payload
    );

  return response.data;
}

export async function deactivateFarm(
  farmId: string
): Promise<void> {
  await apiClient.delete(
    `/farms/${encodeURIComponent(farmId)}`
  );
}