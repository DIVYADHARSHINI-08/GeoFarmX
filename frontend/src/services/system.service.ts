/**
 * GeoFarmX System API Service
 */

import { api, ApiError } from "./api";

import type {
  HealthResponse,
  ApplicationInfoResponse,
} from "../types/system.types";


export async function getSystemHealth(
  signal?: AbortSignal
): Promise<HealthResponse> {

  const data = await api.get<HealthResponse>(
    "/system/health",
    { signal }
  );

  if (
    !data ||
    data.status !== "healthy" ||
    typeof data.application !== "string" ||
    typeof data.version !== "string" ||
    typeof data.timestamp !== "string" ||
    Number.isNaN(Date.parse(data.timestamp))
  ) {
    throw new ApiError(
      "The backend returned an invalid health response."
    );
  }

  return data;
}


export async function getApplicationInfo(
  signal?: AbortSignal
): Promise<ApplicationInfoResponse> {

  const data = await api.get<ApplicationInfoResponse>(
    "/system/info",
    { signal }
  );

  if (
    !data ||
    typeof data.name !== "string" ||
    typeof data.version !== "string" ||
    typeof data.description !== "string" ||
    typeof data.institution !== "string" ||
    typeof data.project_type !== "string" ||
    typeof data.academic_phase !== "string" ||
    typeof data.development_status !== "string" ||
    !Array.isArray(data.planned_modules) ||
    !data.planned_modules.every(
      (module) => typeof module === "string"
    )
  ) {
    throw new ApiError(
      "The backend returned invalid application information."
    );
  }

  return data;
}


export const systemService = {
  getHealth: getSystemHealth,
  getInfo: getApplicationInfo,
};