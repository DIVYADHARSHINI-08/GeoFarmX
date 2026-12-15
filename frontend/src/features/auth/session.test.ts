import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import { AxiosError } from "axios";

import { apiClient } from "../../api/client";

import {
  setAccessToken,
  getAccessToken,
  clearAccessToken,
  invalidateAccessToken,
  subscribeToTokenClear,
} from "../../api/tokenStore";

import {
  createAuthSession,
  isSessionExpired,
} from "./session";

const now = Date.parse(
  "2026-12-16T10:00:00Z"
);

const response = {
  access_token: "synthetic-token",
  token_type: "bearer",
  expires_at: "2026-12-16T10:30:00Z",
  user: {
    id: "synthetic-user",
    full_name: "Test Farmer",
    email: "farmer@example.com",
    role: "farmer",
    is_active: true,
  },
};

afterEach(() => {
  clearAccessToken();
  vi.restoreAllMocks();
});

describe("Authentication session", () => {
  test("creates a valid session", () => {
    const session =
      createAuthSession(response, now);

    expect(session.user.email).toBe(
      "farmer@example.com"
    );

    expect(
      isSessionExpired(session, now)
    ).toBe(false);
  });

  test("detects session expiration", () => {
    const session =
      createAuthSession(response, now);

    expect(
      isSessionExpired(
        session,
        Date.parse("2026-12-16T10:31:00Z")
      )
    ).toBe(true);
  });

  test("rejects already expired sessions", () => {
    expect(() =>
      createAuthSession(
        {
          ...response,
          expires_at: "2026-12-16T09:00:00Z",
        },
        now
      )
    ).toThrow();
  });

  test("rejects invalid expiration timestamps", () => {
    expect(() =>
      createAuthSession(
        {
          ...response,
          expires_at: "invalid-date",
        },
        now
      )
    ).toThrow();
  });

  test("rejects inactive users", () => {
    expect(() =>
      createAuthSession(
        {
          ...response,
          user: {
            ...response.user,
            is_active: false,
          },
        },
        now
      )
    ).toThrow();
  });
});

describe("Session invalidation", () => {
  test("notifies subscribers after logout", () => {
    const listener = vi.fn();

    const unsubscribe =
      subscribeToTokenClear(listener);

    try {
      setAccessToken("synthetic-token");

      clearAccessToken("Signed out");

      expect(listener)
        .toHaveBeenCalledWith("Signed out");

      expect(getAccessToken()).toBeNull();
    } finally {
      unsubscribe();
    }
  });

  test("does not invalidate a newer token", () => {
    setAccessToken("new-token");

    expect(
      invalidateAccessToken("old-token")
    ).toBe(false);

    expect(getAccessToken()).toBe(
      "new-token"
    );
  });

  test("invalidates the current token", () => {
    setAccessToken("current-token");

    expect(
      invalidateAccessToken("current-token")
    ).toBe(true);

    expect(getAccessToken()).toBeNull();
  });

  test("clears a token after backend 401", async () => {
    setAccessToken("synthetic-token");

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
    });

    expect(getAccessToken()).toBeNull();
  });
});