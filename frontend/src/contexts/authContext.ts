import {
  createContext,
  useContext,
} from "react";

import type {
  LoginRequest,
  UserProfile,
} from "../api/auth";

export interface AuthContextValue {
  user: UserProfile | null;

  isAuthenticated: boolean;

  isSigningOut: boolean;

  notice: string;

  signIn: (
    credentials: LoginRequest,
    signal?: AbortSignal
  ) => Promise<void>;

  signOut: () => Promise<void>;
}

export const AuthContext =
  createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth must be used within AuthProvider."
    );
  }

  return context;
}