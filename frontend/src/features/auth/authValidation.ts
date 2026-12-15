export type AuthMode = "login" | "register";

export interface AuthFormValues {
  fullName: string;
  email: string;
  password: string;
  confirmPassword: string;
}

export type AuthFormErrors = Partial<
  Record<keyof AuthFormValues, string>
>;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateAuthForm(
  values: AuthFormValues,
  mode: AuthMode
): AuthFormErrors {
  const errors: AuthFormErrors = {};

  if (
    mode === "register" &&
    !values.fullName.trim()
  ) {
    errors.fullName =
      "Please enter your full name.";
  }

  if (!values.email.trim()) {
    errors.email =
      "Please enter your email address.";
  } else if (
    !EMAIL_PATTERN.test(values.email.trim())
  ) {
    errors.email =
      "Please enter a valid email address.";
  }

  const passwordLength =
    Array.from(values.password).length;

  if (!values.password) {
    errors.password =
      "Please enter your password.";
  } else if (
    mode === "register" &&
    passwordLength < 15
  ) {
    errors.password =
      "Password must contain at least 15 characters.";
  } else if (passwordLength > 128) {
    errors.password =
      "Password must not exceed 128 characters.";
  }

  if (mode === "register") {
    if (!values.confirmPassword) {
      errors.confirmPassword =
        "Please confirm your password.";
    } else if (
      values.password !== values.confirmPassword
    ) {
      errors.confirmPassword =
        "Passwords do not match.";
    }
  }

  return errors;
}