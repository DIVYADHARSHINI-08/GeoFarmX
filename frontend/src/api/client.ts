import axios from "axios";

import {
  API_BASE_URL,
  API_TIMEOUT_MS,
} from "./config";

import {
  getAccessToken,
  invalidateAccessToken,
} from "./tokenStore";

import {
  ApiError,
  normalizeApiError,
} from "./errors";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,

  timeout: API_TIMEOUT_MS,

  headers: {
    Accept: "application/json",
  },

  withCredentials: false,
});

apiClient.interceptors.request.use(
  (config) => {
    const target = new URL(
      apiClient.getUri(config)
    );

    const allowedBase = new URL(API_BASE_URL);

    const basePath =
      allowedBase.pathname.replace(/\/+$/, "");

    const validTarget =
      target.origin === allowedBase.origin &&
      (
        target.pathname === basePath ||
        target.pathname.startsWith(`${basePath}/`)
      );

    if (!validTarget) {
      throw new ApiError(
        "The request targets an unauthorized API address.",
        null,
        "INVALID_API_TARGET"
      );
    }

    const publicPaths = [
      `${basePath}/auth/login`,
      `${basePath}/auth/register`,
    ];

    const path =
      target.pathname.replace(/\/+$/, "");

    const token = getAccessToken();

    if (token && !publicPaths.includes(path)) {
      config.headers.set(
        "Authorization",
        `Bearer ${token}`
      );
    } else {
      config.headers.delete("Authorization");
    }

    return config;
  }
);

apiClient.interceptors.response.use(
  (response) => response,

  (error: unknown) => {
    if (
      axios.isAxiosError(error) &&
      error.response?.status === 401
    ) {
      const authorization =
        error.config?.headers.get(
          "Authorization"
        );

      if (
        typeof authorization === "string" &&
        authorization.startsWith("Bearer ")
      ) {
        const rejectedToken =
          authorization.slice(7);

        invalidateAccessToken(
          rejectedToken,
          "Your session has ended. Please sign in again."
        );
      }
    }

    return Promise.reject(
      normalizeApiError(error)
    );
  }
);