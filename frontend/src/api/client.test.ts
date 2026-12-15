import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import { AxiosError } from "axios";

import { apiClient } from "./client";

import {
  API_BASE_URL,
  API_TIMEOUT_MS,
  normalizeApiBaseUrl,
} from "./config";

import {
  setAccessToken,
  getAccessToken,
  clearAccessToken,
  hasAccessToken,
} from "./tokenStore";

import {
  ApiError,
  normalizeApiError,
} from "./errors";

afterEach(() => {
  clearAccessToken();
});

describe("API configuration", () => {
  test("normalizes the API base URL", () => {
    expect(
      normalizeApiBaseUrl(
        "http://127.0.0.1:8000/"
      )
    ).toBe(
      "http://127.0.0.1:8000/api/v1"
    );
  });

  test("does not duplicate API version", () => {
    expect(
      normalizeApiBaseUrl(
        "http://127.0.0.1:8000/api/v1/"
      )
    ).toBe(
      "http://127.0.0.1:8000/api/v1"
    );
  });

  test("configures the client defaults", () => {
    expect(
      apiClient.defaults.baseURL
    ).toBe(API_BASE_URL);

    expect(
      apiClient.defaults.timeout
    ).toBe(API_TIMEOUT_MS);
  });

  test("rejects unsupported protocols", () => {
    expect(() =>
      normalizeApiBaseUrl(
        "ftp://example.com"
      )
    ).toThrow();
  });
});

describe("Token management", () => {
  test("stores and retrieves an access token", () => {
    setAccessToken("synthetic-test-token");

    expect(getAccessToken()).toBe(
      "synthetic-test-token"
    );

    expect(hasAccessToken()).toBe(true);
  });

  test("clears an access token", () => {
    setAccessToken("synthetic-test-token");

    clearAccessToken();

    expect(getAccessToken()).toBeNull();

    expect(hasAccessToken()).toBe(false);
  });

  test("rejects an empty access token", () => {
    expect(() =>
      setAccessToken(" ")
    ).toThrow();
  });
});

describe("Request interceptors", () => {
  test("attaches an authorization header", async () => {
    setAccessToken("synthetic-test-token");

    const response = await apiClient.get(
      "/auth/me",
      {
        adapter: async (config) => ({
          data: config.headers.get(
            "Authorization"
          ),
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        }),
      }
    );

    expect(response.data).toBe(
      "Bearer synthetic-test-token"
    );
  });

  test("does not attach a token during login", async () => {
    setAccessToken("synthetic-test-token");

    const response = await apiClient.post(
      "/auth/login",
      {},
      {
        adapter: async (config) => ({
          data: config.headers.has(
            "Authorization"
          ),
          status: 200,
          statusText: "OK",
          headers: {},
          config,
        }),
      }
    );

    expect(response.data).toBe(false);
  });

  test("blocks external API requests", async () => {
    const adapter = vi.fn();

    await expect(
      apiClient.get(
        "https://example.com",
        { adapter }
      )
    ).rejects.toMatchObject({
      code: "INVALID_API_TARGET",
    });

    expect(adapter).not.toHaveBeenCalled();
  });
});

describe("API error handling", () => {
  test("normalizes network errors", () => {
    const error = new AxiosError(
      "Network Error",
      "ERR_NETWORK"
    );

    const normalized =
      normalizeApiError(error);

    expect(normalized).toBeInstanceOf(
      ApiError
    );

    expect(normalized.code).toBe(
      "NETWORK_ERROR"
    );
  });

  test("normalizes timeout errors", () => {
    const error = new AxiosError(
      "Timeout",
      "ECONNABORTED"
    );

    expect(
      normalizeApiError(error).code
    ).toBe("REQUEST_TIMEOUT");
  });

  test("normalizes unauthorized responses", async () => {
    await expect(
      apiClient.get("/auth/me", {
        adapter: async (config) => {
          throw new AxiosError(
            "Unauthorized",
            "ERR_BAD_REQUEST",
            config,
            undefined,
            {
              status: 401,
              statusText: "Unauthorized",
              data: {},
              headers: {},
              config,
            }
          );
        },
      })
    ).rejects.toMatchObject({
      status: 401,
      code: "UNAUTHORIZED",
    });
  });

  test("normalizes unexpected errors", () => {
    const normalized =
      normalizeApiError(
        new Error("Internal error")
      );

    expect(normalized.code).toBe(
      "UNKNOWN_ERROR"
    );
  });
});

describe("Real backend integration", () => {
  test.skipIf(
    import.meta.env.VITE_RUN_API_TESTS !== "1"
  )(
    "communicates with the real authentication API",
    async () => {
      clearAccessToken();

      await expect(
        apiClient.get("/auth/me")
      ).rejects.toMatchObject({
        status: 401,
        code: "UNAUTHORIZED",
      });
    },
    20000
  );
});