import {
  afterEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import { apiClient } from "../../api/client";

import {
  loginUser,
  registerUser,
} from "../../api/auth";

import {
  validateAuthForm,
} from "./authValidation";

const validValues = {
  fullName: "Test Farmer",
  email: "farmer@example.com",
  password: "Synthetic Test Password 2026!",
  confirmPassword:
    "Synthetic Test Password 2026!",
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Authentication validation", () => {
  test("accepts valid registration information", () => {
    expect(
      validateAuthForm(validValues, "register")
    ).toEqual({});
  });

  test("accepts valid login information", () => {
    expect(
      validateAuthForm(validValues, "login")
    ).toEqual({});
  });

  test("rejects missing full name", () => {
    const errors = validateAuthForm(
      { ...validValues, fullName: "" },
      "register"
    );

    expect(errors.fullName).toBeDefined();
  });

  test("rejects invalid email", () => {
    const errors = validateAuthForm(
      { ...validValues, email: "invalid-email" },
      "login"
    );

    expect(errors.email).toBeDefined();
  });

  test("rejects short registration password", () => {
    const errors = validateAuthForm(
      { ...validValues, password: "short" },
      "register"
    );

    expect(errors.password).toBeDefined();
  });

  test("rejects mismatched passwords", () => {
    const errors = validateAuthForm(
      {
        ...validValues,
        confirmPassword: "Different Password",
      },
      "register"
    );

    expect(
      errors.confirmPassword
    ).toBeDefined();
  });
});

describe("Authentication API service", () => {
  test("submits login credentials", async () => {
    const credentials = {
      email: validValues.email,
      password: validValues.password,
    };

    const post = vi.spyOn(
      apiClient,
      "post"
    ).mockResolvedValue({
      data: {
        access_token: "synthetic-test-token",
        token_type: "bearer",
        expires_at: "2026-12-31T12:00:00Z",
        user: {
          id: "synthetic-user",
          full_name: "Test Farmer",
          email: validValues.email,
          role: "farmer",
          is_active: true,
        },
      },
    });

    const response =
      await loginUser(credentials);

    expect(post).toHaveBeenCalledWith(
      "/auth/login",
      credentials,
      { signal: undefined }
    );

    expect(response.access_token).toBe(
      "synthetic-test-token"
    );
  });

  test("submits registration information", async () => {
    const payload = {
      full_name: validValues.fullName,
      email: validValues.email,
      password: validValues.password,
    };

    const post = vi.spyOn(
      apiClient,
      "post"
    ).mockResolvedValue({
      data: {
        id: "synthetic-user",
        full_name: payload.full_name,
        email: payload.email,
        role: "farmer",
        is_active: true,
      },
    });

    const response =
      await registerUser(payload);

    expect(post).toHaveBeenCalledWith(
      "/auth/register",
      payload,
      { signal: undefined }
    );

    expect(response.email).toBe(
      payload.email
    );
  });

  test("rejects invalid login responses", async () => {
    vi.spyOn(
      apiClient,
      "post"
    ).mockResolvedValue({
      data: {
        access_token: "",
        token_type: "bearer",
      },
    });

    await expect(
      loginUser({
        email: validValues.email,
        password: validValues.password,
      })
    ).rejects.toMatchObject({
      code: "INVALID_AUTH_RESPONSE",
    });
  });
});