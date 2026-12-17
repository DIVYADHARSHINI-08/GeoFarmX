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

import type { Polygon } from "geojson";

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

  geometry?: unknown;

  centroid?: {
    longitude: number;
    latitude: number;
  };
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

export interface FieldPayload {
  name: string;
  description: string | null;
}

function fieldCollectionPath(
  farmId: string
): string {
  return `/farms/${encodeURIComponent(farmId)}/fields`;
}

function fieldResourcePath(
  farmId: string,
  fieldId: string
): string {
  return `${fieldCollectionPath(farmId)}/${encodeURIComponent(fieldId)}`;
}

export async function getField(
  farmId: string,
  fieldId: string,
  signal?: AbortSignal
): Promise<Field> {
  const response =
    await apiClient.get<Field>(
      fieldResourcePath(farmId, fieldId),
      { signal }
    );

  return response.data;
}

export async function createField(
  farmId: string,
  payload: FieldPayload
): Promise<Field> {
  const response =
    await apiClient.post<Field>(
      fieldCollectionPath(farmId),
      payload
    );

  return response.data;
}

export async function updateField(
  farmId: string,
  fieldId: string,
  payload: FieldPayload
): Promise<Field> {
  const response =
    await apiClient.patch<Field>(
      fieldResourcePath(farmId, fieldId),
      payload
    );

  return response.data;
}

export async function deactivateField(
  farmId: string,
  fieldId: string
): Promise<void> {
  await apiClient.delete(
    fieldResourcePath(farmId, fieldId)
  );
}

export interface DrawnBoundaryRequest {
  geometry: Polygon;
  source: "drawn";
  notes?: string;
}

export async function createDrawnBoundary(
  farmId: string,
  fieldId: string,
  payload: DrawnBoundaryRequest,
): Promise<FieldBoundary> {
  const response = await apiClient.post<FieldBoundary>(
    `${fieldResourcePath(farmId, fieldId)}/boundaries`,
    payload,
  );

  return response.data;
}