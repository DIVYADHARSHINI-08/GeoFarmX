import { environment } from "../config/environment";

import type { DatabaseHealth } from "../types/database.types";


function isDatabaseHealth(
  value: unknown,
): value is DatabaseHealth {

  if (typeof value !== "object" || value === null) {
    return false;
  }

  const data = value as Partial<DatabaseHealth>;

  return (
    (
      data.status === "healthy" ||
      data.status === "unavailable"
    ) &&

    (
      data.database === "connected" ||
      data.database === "unavailable"
    ) &&

    (
      data.postgis === "available" ||
      data.postgis === "unavailable" ||
      data.postgis === "unknown"
    ) &&

    typeof data.checked_at === "string" &&

    Number.isFinite(Date.parse(data.checked_at))
  );
}


export async function getDatabaseHealth(
  signal: AbortSignal,
): Promise<DatabaseHealth> {

  const baseUrl = environment.apiBaseUrl.replace(
    /\/+$/,
    "",
  );

  const response = await fetch(
    `${baseUrl}/system/database`,
    {
      method: "GET",
      signal,
      cache: "no-store",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (
    response.status !== 200 &&
    response.status !== 503
  ) {
    throw new Error(
      "Unable to verify database infrastructure.",
    );
  }

  const data: unknown = await response.json();

  if (!isDatabaseHealth(data)) {
    throw new Error(
      "Invalid database health response.",
    );
  }

  if (
    (response.status === 200) !==
    (data.status === "healthy")
  ) {
    throw new Error(
      "Inconsistent database health response.",
    );
  }

  return data;
}