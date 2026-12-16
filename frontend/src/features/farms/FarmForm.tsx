import { useState } from "react";

import type { FormEvent } from "react";

import {
  Button,
} from "../../components/ui/Button";

import {
  TextInput,
} from "../../components/ui/TextInput";

import type {
  Farm,
  FarmPayload,
} from "../../api/farms";

import {
  buildFarmPayload,
  validateFarmName,
} from "./farmValidation";

interface FarmFormProps {
  farm: Farm | null;

  submitting: boolean;

  onSave: (
    payload: FarmPayload
  ) => Promise<void>;

  onCancel: () => void;
}

export function FarmForm({
  farm,
  submitting,
  onSave,
  onCancel,
}: FarmFormProps) {
  const [name, setName] = useState(
    farm?.name ?? ""
  );

  const [description, setDescription] =
    useState(farm?.description ?? "");

  const [nameError, setNameError] =
    useState<string | undefined>();

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (submitting) {
      return;
    }

    const error = validateFarmName(name);

    setNameError(error);

    if (error) {
      return;
    }

    await onSave(
      buildFarmPayload(name, description)
    );
  }

  return (
    <section className="gf-farm-form-panel">
      <div>
        <h3>
          {farm ? "Edit farm" : "Register farm"}
        </h3>

        <p>
          {farm
            ? "Update your farm information."
            : "Enter the basic information about your agricultural farm."}
        </p>
      </div>

      <form
        className="gf-farm-form"
        onSubmit={handleSubmit}
        noValidate
      >
        <TextInput
          label="Farm name"
          name="name"
          placeholder="Enter farm name"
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
          <label htmlFor="farm-description">
            Description (optional)
          </label>

          <textarea
            id="farm-description"
            name="description"
            rows={4}
            value={description}
            disabled={submitting}
            placeholder="Describe your farm, agricultural activities or other relevant information."
            onChange={(event) =>
              setDescription(
                event.target.value
              )
            }
          />
        </div>

        <div className="gf-farm-form-actions">
          <Button
            type="button"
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
            {farm
              ? "Save changes"
              : "Register farm"}
          </Button>
        </div>
      </form>
    </section>
  );
}