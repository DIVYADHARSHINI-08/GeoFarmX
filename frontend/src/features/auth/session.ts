import type {
  LoginResponse,
  UserProfile,
} from "../../api/auth";

import { ApiError } from "../../api/errors";

export interface AuthSession {
  user: UserProfile;
  expiresAt: number;
}

export function createAuthSession(
  response: LoginResponse,
  now = Date.now()
): AuthSession {
  const expiresAt =
    Date.parse(response.expires_at);

  if (
    !Number.isFinite(expiresAt) ||
    expiresAt <= now
  ) {
    throw new ApiError(
      "The authentication session is invalid or expired.",
      null,
      "INVALID_SESSION"
    );
  }

  if (
    !response.user ||
    typeof response.user.full_name !== "string" ||
    typeof response.user.email !== "string" ||
    response.user.is_active !== true
  ) {
    throw new ApiError(
      "The authenticated user information is invalid.",
      null,
      "INVALID_USER"
    );
  }

  return {
    user: response.user,
    expiresAt,
  };
}

export function isSessionExpired(
  session: AuthSession,
  now = Date.now()
): boolean {
  return now >= session.expiresAt;
}