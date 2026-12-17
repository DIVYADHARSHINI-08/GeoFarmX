import {
  useEffect,
  useRef,
  useState,
} from "react";

import { Link } from "react-router";

import {
  Layers,
  Plus,
  Search,
  Pencil,
  Archive,
  RefreshCw,
} from "lucide-react";

import {
  Button,
} from "../../components/ui/Button";

import {
  StatusBadge,
} from "../../components/ui/StatusBadge";

import {
  createField,
  updateField,
  deactivateField,
} from "../../api/fields";

import type {
  Field,
  FieldPayload,
} from "../../api/fields";

import {
  normalizeApiError,
} from "../../api/errors";

import {
  getFieldOverview,
  formatBoundaryArea,
} from "./fieldService";

import type {
  FieldOverview,
} from "./fieldService";

import {
  filterFields,
} from "./fieldValidation";

import {
  FieldForm,
} from "./FieldForm";

interface FieldWorkspaceProps {
  farmId: string;

  farmName: string;

  onBusyChange: (
    busy: boolean
  ) => void;
}

type FieldState =
  | { status: "loading" }
  | {
      status: "success";
      records: FieldOverview[];
    }
  | {
      status: "error";
      message: string;
    };

type FieldEditor =
  | { mode: "create" }
  | {
      mode: "edit";
      field: Field;
    }
  | null;

export function FieldWorkspace({
  farmId,
  farmName,
  onBusyChange,
}: FieldWorkspaceProps) {
  const [state, setState] =
    useState<FieldState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);

  const [search, setSearch] =
    useState("");

  const [editor, setEditor] =
    useState<FieldEditor>(null);

  const [confirmField, setConfirmField] =
    useState<Field | null>(null);

  const [busy, setBusy] =
    useState(false);

  const [notice, setNotice] =
    useState("");

  const [actionError, setActionError] =
    useState("");

  const mutationLock = useRef(false);

  useEffect(() => {
    const controller =
      new AbortController();

    getFieldOverview(
      farmId,
      controller.signal
    )
      .then((records) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",
            records,
          });
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({
            status: "error",

            message:
              normalizeApiError(error).message,
          });
        }
      });

    return () => {
      controller.abort();
    };
  }, [farmId, requestVersion]);

  function reloadFields() {
    setState({ status: "loading" });

    setRequestVersion(
      (previous) => previous + 1
    );
  }

  async function mutate(
    operation: () => Promise<unknown>,
    successMessage: string
  ) {
    if (mutationLock.current) {
      return;
    }

    mutationLock.current = true;

    setBusy(true);
    onBusyChange(true);

    setNotice("");
    setActionError("");

    try {
      await operation();

      setNotice(successMessage);

      setEditor(null);
      setConfirmField(null);
      setSearch("");

      reloadFields();
    } catch (error) {
      const apiError =
        normalizeApiError(error);

      setActionError(
        apiError.status === null
          ? `${apiError.message} Close the form and refresh before retrying.`
          : apiError.message
      );
    } finally {
      mutationLock.current = false;

      setBusy(false);
      onBusyChange(false);
    }
  }

  async function handleSave(
    payload: FieldPayload
  ) {
    if (!editor) {
      return;
    }

    if (editor.mode === "create") {
      await mutate(
        () =>
          createField(farmId, payload),

        "Field registered successfully."
      );
    } else {
      const fieldId = editor.field.id;

      await mutate(
        () =>
          updateField(
            farmId,
            fieldId,
            payload
          ),

        "Field updated successfully."
      );
    }
  }

  async function handleDeactivate() {
    if (!confirmField) {
      return;
    }

    const fieldId = confirmField.id;

    await mutate(
      () =>
        deactivateField(farmId, fieldId),

      "Field deactivated successfully."
    );
  }

  const records =
    state.status === "success"
      ? state.records
      : [];

  const visibleRecords =
    filterFields(records, search);

  const actionOpen =
    editor !== null ||
    confirmField !== null;

  return (
    <section className="gf-field-workspace">
      <div className="gf-farms-heading">
        <div>
          <h2>{farmName}</h2>

          <p>
            Agricultural fields registered
            within this farm.
          </p>
        </div>

        <Button
          disabled={
            busy ||
            actionOpen ||
            state.status !== "success"
          }
          onClick={() => {
            setNotice("");
            setActionError("");

            setEditor({
              mode: "create",
            });
          }}
        >
          <Plus size={18} />

          Register field
        </Button>
      </div>

      {notice && (
        <div
          className="gf-farms-success"
          role="status"
        >
          {notice}
        </div>
      )}

      {actionError && (
        <div
          className="gf-farms-error"
          role="alert"
        >
          {actionError}
        </div>
      )}

      {editor && (
        <FieldForm
          key={
            editor.mode === "edit"
              ? editor.field.id
              : "create"
          }
          field={
            editor.mode === "edit"
              ? editor.field
              : null
          }
          submitting={busy}
          onSave={handleSave}
          onCancel={() => {
            setEditor(null);
            setActionError("");
          }}
        />
      )}

      {confirmField && (
        <section
          className="gf-farm-confirmation"
          aria-labelledby="field-deactivate-title"
        >
          <h3 id="field-deactivate-title">
            Deactivate field?
          </h3>

          <p>
            You are about to deactivate{" "}
            <strong>{confirmField.name}</strong>.
            It will no longer appear in
            the active field list.
          </p>

          <div className="gf-farm-form-actions">
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setConfirmField(null);
                setActionError("");
              }}
            >
              Cancel
            </Button>

            <Button
              variant="danger"
              loading={busy}
              disabled={busy}
              onClick={() => {
                void handleDeactivate();
              }}
            >
              Confirm deactivation
            </Button>
          </div>
        </section>
      )}

      <div className="gf-farm-toolbar">
        <div className="gf-farm-search">
          <Search size={18} />

          <input
            type="search"
            aria-label="Search fields"
            placeholder="Search your fields..."
            value={search}
            onChange={(event) =>
              setSearch(event.target.value)
            }
          />
        </div>

        <Button
          variant="secondary"
          disabled={
            busy ||
            actionOpen ||
            state.status === "loading"
          }
          onClick={() => {
            setNotice("");
            setActionError("");

            reloadFields();
          }}
        >
          <RefreshCw size={16} />

          Refresh
        </Button>
      </div>

      {state.status === "loading" && (
        <div
          className="gf-farms-empty"
          role="status"
        >
          Loading fields...
        </div>
      )}

      {state.status === "error" && (
        <div
          className="gf-farms-error"
          role="alert"
        >
          {state.message}
        </div>
      )}

      {state.status === "success" && (
        <>
          <p className="gf-farms-count">
            Showing {visibleRecords.length} of{" "}
            {records.length} registered fields
          </p>

          {visibleRecords.length === 0 ? (
            <div className="gf-farms-empty">
              <Layers size={42} />

              <h3>
                {records.length === 0
                  ? "No registered fields"
                  : "No matching fields"}
              </h3>

              <p>
                {records.length === 0
                  ? "Register your first agricultural field."
                  : "Try another search term."}
              </p>
            </div>
          ) : (
            <div className="gf-farms-grid">
              {visibleRecords.map(
                ({
                  field,
                  boundary,
                  boundaryStatus,
                }) => (
                  <article
                    key={field.id}
                    className="gf-farm-card"
                  >
                    <div className="gf-farm-card-top">
                      <div className="gf-farm-icon">
                        <Layers size={28} />
                      </div>

                      <StatusBadge
                        variant={
                          boundaryStatus === "mapped"
                            ? "success"
                            : boundaryStatus === "unmapped"
                              ? "warning"
                              : "danger"
                        }
                      >
                        {boundaryStatus === "mapped"
                          ? "Mapped"
                          : boundaryStatus === "unmapped"
                            ? "Not mapped"
                            : "Unavailable"}
                      </StatusBadge>
                    </div>

                    <div className="gf-farm-card-content">
                      <h3>{field.name}</h3>

                      <p>
                        {field.description ||
                          "No description provided."}
                      </p>
                    </div>

                    <div className="gf-field-area">
                      <span>Registered area</span>

                      <strong>
                        {boundary
                          ? formatBoundaryArea(
                              boundary.area_hectares
                            )
                          : "—"}
                      </strong>

                      {boundary && (
                        <small>
                          Boundary version{" "}
                          {boundary.version}
                        </small>
                      )}
                    </div>

                    <div className="gf-farm-card-actions">
                        {field.is_active && !busy && !actionOpen && (
  <Link
    to={`/map?farmId=${encodeURIComponent(farmId)}&fieldId=${encodeURIComponent(field.id)}`}
    className="gf-fields-link"
  >
    Open GIS
  </Link>
)}
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={
                          busy || actionOpen
                        }
                        onClick={() => {
                          setNotice("");
                          setActionError("");

                          setEditor({
                            mode: "edit",
                            field,
                          });
                        }}
                      >
                        <Pencil size={15} />

                        Edit
                      </Button>

                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={
                          busy ||
                          actionOpen ||
                          !field.is_active
                        }
                        onClick={() => {
                          setNotice("");
                          setActionError("");

                          setConfirmField(field);
                        }}
                      >
                        <Archive size={15} />

                        Deactivate
                      </Button>
                    </div>
                  </article>
                )
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}