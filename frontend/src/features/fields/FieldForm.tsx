import { useState } from "react";

import type { FormEvent } from "react";

import {
  Button,
} from "../../components/ui/Button";

import {
  TextInput,
} from "../../components/ui/TextInput";

import type {
  Field,
  FieldPayload,
} from "../../api/fields";

import {
  buildFieldPayload,
  validateFieldName,
} from "./fieldValidation";

interface FieldFormProps {
  field: Field | null;

  submitting: boolean;

  onSave: (
    payload: FieldPayload
  ) => Promise<void>;

  onCancel: () => void;
}

export function FieldForm({
  field,
  submitting,
  onSave,
  onCancel,
}: FieldFormProps) {
  const [name, setName] =
    useState(field?.name ?? "");

  const [description, setDescription] =
    useState(field?.description ?? "");

  const [nameError, setNameError] =
    useState<string | undefined>();

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (submitting) {
      return;
    }

    const error =
      validateFieldName(name);

    setNameError(error);

    if (error) {
      return;
    }

    await onSave(
      buildFieldPayload(
        name,
        description
      )
    );
  }

  return (
    <section className="gf-farm-form-panel">
      <div>
        <h3>
          {field
            ? "Edit field"
            : "Register field"}
        </h3>

        <p>
          {field
            ? "Update the agricultural field information."
            : "Create a field within the selected farm."}
        </p>
      </div>

      <form
        className="gf-farm-form"
        onSubmit={handleSubmit}
        noValidate
      >
        <TextInput
          label="Field name"
          name="name"
          placeholder="Enter field name"
          value={name}
          error={nameError}
          required
          disabled={submitting}
          onChange={(event) => {
            setName(event.target.value);
            setNameError(undefined);
          }}
        />

        <div className="gf-farm-description">
          <label htmlFor="field-description">
            Description (optional)
          </label>

          <textarea
            id="field-description"
            name="description"
            rows={4}
            value={description}
            disabled={submitting}
            placeholder="Describe the agricultural field."
            onChange={(event) =>
              setDescription(
                event.target.value
              )
            }
          />
        </div>

        <div className="gf-farm-form-actions">
          <Button
            variant="secondary"
            disabled={submitting}
            onClick={onCancel}
          >
            Cancel
          </Button>

          <Button
            type="submit"
            loading={submitting}
            disabled={submitting}
          >
            {field
              ? "Save changes"
              : "Register field"}
          </Button>
        </div>
      </form>
    </section>
  );
}