/**
 * GeoFarmX Centralized REST API Client
 *
 * Handles HTTP requests, response parsing,
 * timeout management and API errors.
 */

import { environment } from "../config/environment";


export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}


interface ApiRequestOptions extends RequestInit {
  timeoutMs?: number;
}


export async function apiRequest<T>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<T> {

  const {
    timeoutMs = 10000,
    signal: externalSignal,
    ...requestOptions
  } = options;

  const controller = new AbortController();

  let timedOut = false;

  const cancelRequest = () => {
    controller.abort();
  };

  if (externalSignal?.aborted) {
    controller.abort();
  } else {
    externalSignal?.addEventListener(
      "abort",
      cancelRequest,
      { once: true }
    );
  }

  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const normalizedEndpoint = endpoint.startsWith("/")
    ? endpoint
    : `/${endpoint}`;

  const url =
    `${environment.apiBaseUrl}${normalizedEndpoint}`;

  const headers = new Headers(requestOptions.headers);

  headers.set("Accept", "application/json");

  try {
    const response = await fetch(url, {
      ...requestOptions,
      headers,
      signal: controller.signal,
    });

    if (!response.ok) {
      let message =
        `API request failed (${response.status})`;

      try {
        const errorData = await response.json();

        if (typeof errorData.detail === "string") {
          message = errorData.detail;
        }
      } catch {
        // Retain the default HTTP error message.
      }

      throw new ApiError(message, response.status);
    }

    return (await response.json()) as T;

  } catch (error) {

    if (timedOut) {
      throw new ApiError(
        "The server took too long to respond. Please try again.",
        408
      );
    }

    if (controller.signal.aborted) {
      throw error;
    }

    if (error instanceof ApiError) {
      throw error;
    }

    if (error instanceof SyntaxError) {
      throw new ApiError(
        "The server returned an invalid JSON response."
      );
    }

    if (error instanceof TypeError) {
      throw new ApiError(
        "Unable to connect to the GeoFarmX backend."
      );
    }

    throw new ApiError(
      "An unexpected API error occurred."
    );

  } finally {

    clearTimeout(timeout);

    externalSignal?.removeEventListener(
      "abort",
      cancelRequest
    );
  }
}


export const api = {

  get<T>(
    endpoint: string,
    options: ApiRequestOptions = {}
  ): Promise<T> {

    return apiRequest<T>(endpoint, {
      ...options,
      method: "GET",
    });
  },

  post<T>(
    endpoint: string,
    data: unknown,
    options: ApiRequestOptions = {}
  ): Promise<T> {

    const headers = new Headers(options.headers);

    headers.set("Content-Type", "application/json");

    return apiRequest<T>(endpoint, {
      ...options,
      method: "POST",
      headers,
      body: JSON.stringify(data),
    });
  },
};