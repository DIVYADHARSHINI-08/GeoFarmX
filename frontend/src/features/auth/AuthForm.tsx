import {
  useEffect,
  useRef,
  useState,
} from "react";

import type { FormEvent } from "react";

import {
  Link,
  useNavigate,
  useLocation,
} from "react-router";

import { Eye, EyeOff } from "lucide-react";

import { Button } from "../../components/ui/Button";
import { TextInput } from "../../components/ui/TextInput";

import {
  registerUser,
} from "../../api/auth";

import {
  useAuth,
} from "../../contexts/authContext";

import {
  normalizeApiError,
} from "../../api/errors";

import {
  validateAuthForm,
} from "./authValidation";

import type {
  AuthMode,
  AuthFormValues,
  AuthFormErrors,
} from "./authValidation";

interface AuthFormProps {
  mode: AuthMode;
}

const initialValues: AuthFormValues = {
  fullName: "",
  email: "",
  password: "",
  confirmPassword: "",
};

export function AuthForm({
  mode,
}: AuthFormProps) {
  const navigate = useNavigate();

  const {signIn, notice } = useAuth();

  const location = useLocation();

  const isRegister = mode === "register";

  const [values, setValues] =
    useState<AuthFormValues>(initialValues);

  const [errors, setErrors] =
    useState<AuthFormErrors>({});

  const [serverError, setServerError] =
    useState("");

  const [showPassword, setShowPassword] =
    useState(false);

  const [submitting, setSubmitting] =
    useState(false);

  const requestRef =
    useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      requestRef.current?.abort();
    };
  }, []);

  const registrationCompleted =
    !isRegister &&
    (
      location.state as
        { registered?: boolean } | null
    )?.registered === true;

  function updateField(
    field: keyof AuthFormValues,
    value: string
  ) {
    setValues((previous) => ({
      ...previous,
      [field]: value,
    }));

    setErrors((previous) => {
      const next = { ...previous };

      delete next[field];

      return next;
    });

    setServerError("");
  }

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (submitting || requestRef.current) {
      return;
    }

    setServerError("");

    const validationErrors =
      validateAuthForm(values, mode);

    setErrors(validationErrors);

    if (
      Object.keys(validationErrors).length > 0
    ) {
      return;
    }

    const controller = new AbortController();

    requestRef.current = controller;

    setSubmitting(true);

    try {
      if (isRegister) {
        await registerUser(
          {
            full_name: values.fullName.trim(),
            email: values.email.trim(),
            password: values.password,
          },
          controller.signal
        );

        if (controller.signal.aborted) {
          return;
        }

        setValues(initialValues);

        navigate("/login", {
          replace: true,
          state: { registered: true },
        });
      } else {
        await signIn(
        {
            email: values.email.trim(),
            password: values.password,
        },
        controller.signal
        );

        if (controller.signal.aborted) {
        return;
        }    

        setValues(initialValues);

        navigate("/dashboard", {
          replace: true,
        });
      }
    } catch (error) {
      if (controller.signal.aborted) {
        return;
      }

      const apiError =
        normalizeApiError(error);

      if (
        !isRegister &&
        [401, 403].includes(apiError.status ?? 0)
      ) {
        setServerError(
          "Unable to sign in. Please check your credentials."
        );
      } else if (
        isRegister &&
        apiError.status === 409
      ) {
        setServerError(
          "Unable to create an account with the submitted information."
        );
      } else {
        setServerError(apiError.message);
      }
    } finally {
      requestRef.current = null;

      if (!controller.signal.aborted) {
        setSubmitting(false);
      }
    }
  }

  return (
    <section
      className="gf-auth-card"
      aria-labelledby="auth-title"
    >
      <div className="gf-auth-heading">
        <h2 id="auth-title">
          {isRegister
            ? "Create an account"
            : "Welcome back"}
        </h2>

        <p>
          {isRegister
            ? "Create your GeoFarmX farmer account."
            : "Sign in to your farm workspace."}
        </p>
      </div>

      {registrationCompleted && (
        <div
          className="gf-auth-success"
          role="status"
        >
          Account created successfully.
          You can now sign in.
        </div>
      )}

      {serverError && (
        <div
          className="gf-auth-error"
          role="alert"
        >
          {serverError}
        </div>
      )}

      {notice && !isRegister && !serverError && (
        <div
            className="gf-auth-error"
            role="status"
        >
            {notice}
        </div>
        )}

      <form
        className="gf-auth-form"
        onSubmit={handleSubmit}
        noValidate
      >
        {isRegister && (
          <TextInput
            label="Full name"
            name="full_name"
            placeholder="Enter your full name"
            autoComplete="name"
            value={values.fullName}
            error={errors.fullName}
            disabled={submitting}
            required
            onChange={(event) =>
              updateField(
                "fullName",
                event.target.value
              )
            }
          />
        )}

        <TextInput
          label="Email address"
          name="email"
          type="email"
          placeholder="you@example.com"
          autoComplete={
            isRegister ? "email" : "username"
          }
          value={values.email}
          error={errors.email}
          disabled={submitting}
          required
          onChange={(event) =>
            updateField(
              "email",
              event.target.value
            )
          }
        />

        <TextInput
          label="Password"
          name="password"
          type={
            showPassword ? "text" : "password"
          }
          autoComplete={
            isRegister
              ? "new-password"
              : "current-password"
          }
          placeholder="Enter your password"
          value={values.password}
          error={errors.password}
          disabled={submitting}
          required
          onChange={(event) =>
            updateField(
              "password",
              event.target.value
            )
          }
        />

        {isRegister && (
          <>
            <p className="gf-auth-hint">
              Use between 15 and 128 characters.
            </p>

            <TextInput
              label="Confirm password"
              name="confirm_password"
              type={
                showPassword
                  ? "text"
                  : "password"
              }
              autoComplete="new-password"
              placeholder="Confirm your password"
              value={values.confirmPassword}
              error={errors.confirmPassword}
              disabled={submitting}
              required
              onChange={(event) =>
                updateField(
                  "confirmPassword",
                  event.target.value
                )
              }
            />
          </>
        )}

        <button
          type="button"
          className="gf-password-toggle"
          aria-pressed={showPassword}
          disabled={submitting}
          onClick={() =>
            setShowPassword((previous) =>
              !previous
            )
          }
        >
          {showPassword
            ? <EyeOff size={16} />
            : <Eye size={16} />}

          {showPassword
            ? "Hide password"
            : "Show password"}
        </button>

        <Button
          type="submit"
          className="gf-auth-submit"
          loading={submitting}
          disabled={submitting}
        >
          {submitting
            ? "Please wait..."
            : isRegister
              ? "Create account"
              : "Sign in"}
        </Button>
      </form>

      <div className="gf-auth-switch">
        {isRegister
          ? "Already have an account?"
          : "New to GeoFarmX?"}

        {!submitting && (
          <Link
            to={isRegister ? "/login" : "/register"}
          >
            {isRegister
              ? "Sign in"
              : "Create an account"}
          </Link>
        )}
      </div>
    </section>
  );
}