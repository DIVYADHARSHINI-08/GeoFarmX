export function normalizeApiBaseUrl(value: string): string {
  const url = new URL(value.trim());

  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new Error("Invalid GeoFarmX API base URL.");
  }

  const pathname = url.pathname.replace(/\/+$/, "");

  url.pathname = pathname.endsWith("/api/v1")
    ? pathname
    : `${pathname}/api/v1`;

  return url.toString().replace(/\/+$/, "");
}

const configuredBaseUrl =
  import.meta.env.VITE_API_BASE_URL?.trim() ||
  (import.meta.env.DEV
    ? "http://127.0.0.1:8000"
    : "");

if (!configuredBaseUrl) {
  throw new Error(
    "VITE_API_BASE_URL must be configured."
  );
}

export const API_BASE_URL =
  normalizeApiBaseUrl(configuredBaseUrl);

export const API_TIMEOUT_MS = 15000;