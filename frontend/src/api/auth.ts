import { apiClient } from "./client";
import { ApiError } from "./errors";

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegistrationRequest {
  full_name: string;
  email: string;
  password: string;
}

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserProfile;
}

export async function loginUser(
  credentials: LoginRequest,
  signal?: AbortSignal
): Promise<LoginResponse> {
  const response =
    await apiClient.post<LoginResponse>(
      "/auth/login",
      credentials,
      { signal }
    );

  const data = response.data;

  if (
    typeof data?.access_token !== "string" ||
    !data.access_token.trim() ||
    data.token_type?.toLowerCase() !== "bearer"
  ) {
    throw new ApiError(
      "The server returned an invalid authentication response.",
      null,
      "INVALID_AUTH_RESPONSE"
    );
  }

  return data;
}

export async function registerUser(
  payload: RegistrationRequest,
  signal?: AbortSignal
): Promise<UserProfile> {
  const response =
    await apiClient.post<UserProfile>(
      "/auth/register",
      payload,
      { signal }
    );

  return response.data;
}

export async function getCurrentUser():
  Promise<UserProfile> {
  const response =
    await apiClient.get<UserProfile>(
      "/auth/me"
    );

  return response.data;
}

export async function logoutUser():
  Promise<void> {
  await apiClient.post("/auth/logout");
}