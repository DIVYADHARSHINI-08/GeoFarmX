/**
 * GeoFarmX Centralized Frontend Configuration
 */

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL;

if (!apiBaseUrl) {
  throw new Error(
    "VITE_API_BASE_URL is missing from the environment configuration."
  );
}

// Validate API URL
const parsedApiUrl = new URL(apiBaseUrl);

if (!["http:", "https:"].includes(parsedApiUrl.protocol)) {
  throw new Error(
    "The API base URL must use HTTP or HTTPS."
  );
}

export const environment = Object.freeze({
  appName:
    import.meta.env.VITE_APP_NAME || "GeoFarmX",

  appVersion:
    import.meta.env.VITE_APP_VERSION || "0.1.0",

  appEnvironment:
    import.meta.env.VITE_APP_ENVIRONMENT ||
    "development",

  apiBaseUrl: apiBaseUrl.replace(/\/+$/, ""),

  isDevelopment: import.meta.env.DEV,

  isProduction: import.meta.env.PROD,
});