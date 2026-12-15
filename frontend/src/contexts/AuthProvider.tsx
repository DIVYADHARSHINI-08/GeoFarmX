import {
  useEffect,
  useState,
} from "react";

import type { ReactNode } from "react";

import {
  AuthContext,
} from "./authContext";

import {
  loginUser,
  logoutUser,
} from "../api/auth";

import type {
  LoginRequest,
} from "../api/auth";

import {
  setAccessToken,
  getAccessToken,
  clearAccessToken,
  invalidateAccessToken,
  subscribeToTokenClear,
} from "../api/tokenStore";

import {
  normalizeApiError,
} from "../api/errors";

import {
  createAuthSession,
  isSessionExpired,
} from "../features/auth/session";

import type {
  AuthSession,
} from "../features/auth/session";

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({
  children,
}: AuthProviderProps) {
  const [session, setSession] =
    useState<AuthSession | null>(null);

  const [isSigningOut, setSigningOut] =
    useState(false);

  const [notice, setNotice] =
    useState("");

  useEffect(() => {
    return subscribeToTokenClear(
      (reason) => {
        setSession(null);

        if (reason) {
          setNotice(reason);
        }
      }
    );
  }, []);

  useEffect(() => {
    if (!session) {
      return;
    }

    const token = getAccessToken();

    if (!token) {
      return;
    }

    function checkExpiration() {
      if (
        token &&
        session &&
        isSessionExpired(session)
      ) {
        invalidateAccessToken(
          token,
          "Your session has expired. Please sign in again."
        );
      }
    }

    const remainingTime = Math.max(
      0,
      session.expiresAt - Date.now()
    );

    const timer = window.setTimeout(
      checkExpiration,
      remainingTime
    );

    window.addEventListener(
      "focus",
      checkExpiration
    );

    document.addEventListener(
      "visibilitychange",
      checkExpiration
    );

    return () => {
      window.clearTimeout(timer);

      window.removeEventListener(
        "focus",
        checkExpiration
      );

      document.removeEventListener(
        "visibilitychange",
        checkExpiration
      );
    };
  }, [session]);

  async function signIn(
    credentials: LoginRequest,
    signal?: AbortSignal
  ): Promise<void> {
    setNotice("");

    const response = await loginUser(
      credentials,
      signal
    );

    if (signal?.aborted) {
      return;
    }

    const nextSession =
      createAuthSession(response);

    setAccessToken(
      response.access_token
    );

    setSession(nextSession);
  }

  async function signOut(): Promise<void> {
    if (isSigningOut) {
      return;
    }

    const token = getAccessToken();

    if (!token) {
      setSession(null);
      return;
    }

    setSigningOut(true);

    setNotice("");

    try {
      await logoutUser();
    } catch (error) {
      const apiError =
        normalizeApiError(error);

      if (
        apiError.status !== 401 &&
        getAccessToken() === token
      ) {
        setNotice(
          "Signed out locally, but server-side logout could not be confirmed."
        );
      }
    } finally {
      if (getAccessToken() === token) {
        clearAccessToken();
      }

      setSigningOut(false);
    }
  }

  return (
    <AuthContext.Provider
      value={{
        user: session?.user ?? null,

        isAuthenticated: session !== null,

        isSigningOut,

        notice,

        signIn,

        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}