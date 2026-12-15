import {
  forwardRef,
  useId,
} from "react";

import type {
  InputHTMLAttributes,
} from "react";


interface TextInputProps
  extends InputHTMLAttributes<HTMLInputElement> {

  label: string;

  hint?: string;

  error?: string;
}


export const TextInput = forwardRef<
  HTMLInputElement,
  TextInputProps
>(function TextInput({
  label,
  hint,
  error,
  id,
  className = "",
  "aria-describedby": describedBy,
  ...props
}, ref) {

  const generatedId = useId();

  const inputId = id ?? generatedId;

  const hintId = `${inputId}-hint`;

  const errorId = `${inputId}-error`;

  const descriptionIds = [
    describedBy,
    hint ? hintId : undefined,
    error ? errorId : undefined,
  ].filter(Boolean).join(" ");

  return (
    <div className="gf-input-group">

      <label
        htmlFor={inputId}
        className="gf-label"
      >
        {label}

        {props.required && (
          <span
            className="gf-required"
            aria-hidden="true"
          >
            *
          </span>
        )}
      </label>

      <input
        {...props}
        ref={ref}
        id={inputId}
        aria-invalid={
          error
            ? true
            : props["aria-invalid"]
        }
        aria-describedby={
          descriptionIds || undefined
        }
        className={[
          "gf-input",
          error ? "gf-input--error" : "",
          className,
        ].filter(Boolean).join(" ")}
      />

      {hint && (
        <p
          id={hintId}
          className="gf-input-hint"
        >
          {hint}
        </p>
      )}

      {error && (
        <p
          id={errorId}
          className="gf-input-error"
          role="alert"
        >
          {error}
        </p>
      )}

    </div>
  );
});