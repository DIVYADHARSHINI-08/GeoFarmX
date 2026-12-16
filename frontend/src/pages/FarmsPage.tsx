import {
  useEffect,
  useRef,
  useState,
} from "react";

import { Link } from "react-router";

import { Layers } from "lucide-react";

import {
  Sprout,
  Plus,
  Search,
  Pencil,
  Archive,
  RefreshCw,
} from "lucide-react";

import {
  Button,
} from "../components/ui/Button";

import {
  StatusBadge,
} from "../components/ui/StatusBadge";

import {
  listFarms,
  createFarm,
  updateFarm,
  deactivateFarm,
} from "../api/farms";

import type {
  Farm,
  FarmPayload,
} from "../api/farms";

import {
  normalizeApiError,
} from "../api/errors";

import {
  FarmForm,
} from "../features/farms/FarmForm";

import {
  filterFarms,
} from "../features/farms/farmValidation";

import "../styles/farms.css";

type FarmListState =
  | { status: "loading" }
  | {
      status: "success";
      farms: Farm[];
    }
  | {
      status: "error";
      message: string;
    };

type FarmEditor =
  | { mode: "create" }
  | { mode: "edit"; farm: Farm }
  | null;

export function FarmsPage() {
  const [state, setState] =
    useState<FarmListState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);

  const [search, setSearch] =
    useState("");

  const [editor, setEditor] =
    useState<FarmEditor>(null);

  const [confirmFarm, setConfirmFarm] =
    useState<Farm | null>(null);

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

    listFarms(controller.signal)
      .then((farms) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",
            farms,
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
  }, [requestVersion]);

  function reloadFarms() {
    setState({ status: "loading" });

    setRequestVersion(
      (previous) => previous + 1
    );
  }

  function openCreateForm() {
    setNotice("");
    setActionError("");
    setConfirmFarm(null);

    setEditor({ mode: "create" });
  }

  function openEditForm(farm: Farm) {
    setNotice("");
    setActionError("");
    setConfirmFarm(null);

    setEditor({
      mode: "edit",
      farm,
    });
  }

  async function handleSave(
    payload: FarmPayload
  ) {
    if (!editor || mutationLock.current) {
      return;
    }

    mutationLock.current = true;

    setBusy(true);
    setNotice("");
    setActionError("");

    try {
      if (editor.mode === "create") {
        await createFarm(payload);

        setNotice(
          "Farm registered successfully."
        );
      } else {
        await updateFarm(
          editor.farm.id,
          payload
        );

        setNotice(
          "Farm information updated successfully."
        );
      }

      setEditor(null);
      setSearch("");

      reloadFarms();
    } catch (error) {
      const apiError =
        normalizeApiError(error);

      setActionError(
        apiError.status === null
          ? `${apiError.message} Refresh the farm list before retrying.`
          : apiError.message
      );
    } finally {
      mutationLock.current = false;

      setBusy(false);
    }
  }

  async function handleDeactivate() {
    if (
      !confirmFarm ||
      mutationLock.current
    ) {
      return;
    }

    mutationLock.current = true;

    setBusy(true);
    setNotice("");
    setActionError("");

    try {
      await deactivateFarm(
        confirmFarm.id
      );

      setConfirmFarm(null);

      setNotice(
        "Farm deactivated successfully."
      );

      reloadFarms();
    } catch (error) {
      setActionError(
        normalizeApiError(error).message
      );
    } finally {
      mutationLock.current = false;

      setBusy(false);
    }
  }

  const farms =
    state.status === "success"
      ? state.farms
      : [];

  const visibleFarms =
    filterFarms(farms, search);

  const actionOpen =
    editor !== null ||
    confirmFarm !== null;

  return (
    <section className="gf-farms-page">
      <div className="gf-farms-heading">
        <div>
          <h2>My Farms</h2>

          <p>
            Register and manage your
            agricultural farms.
          </p>
        </div>

        <Button
          onClick={openCreateForm}
          disabled={
            busy ||
            actionOpen ||
            state.status !== "success"
          }
        >
          <Plus size={18} />

          Register farm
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
        <FarmForm
          key={
            editor.mode === "edit"
              ? editor.farm.id
              : "create"
          }
          farm={
            editor.mode === "edit"
              ? editor.farm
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

      {confirmFarm && (
        <section
          className="gf-farm-confirmation"
          aria-labelledby="deactivate-title"
        >
          <h3 id="deactivate-title">
            Deactivate farm?
          </h3>

          <p>
            You are about to deactivate{" "}
            <strong>{confirmFarm.name}</strong>.
          </p>

          <p>
            It will no longer appear in your
            active farm list. Related field
            information may become inaccessible
            through active farm views.
          </p>

          <div className="gf-farm-form-actions">
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setConfirmFarm(null);
                setActionError("");
              }}
            >
              Cancel
            </Button>

            <Button
              variant="danger"
              disabled={busy}
              loading={busy}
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
            aria-label="Search farms"
            placeholder="Search your farms..."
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

            reloadFarms();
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
          Loading farms...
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
            Showing {visibleFarms.length} of{" "}
            {farms.length} registered farms
          </p>

          {visibleFarms.length === 0 ? (
            <div className="gf-farms-empty">
              <Sprout size={42} />

              <h3>
                {farms.length === 0
                  ? "No registered farms"
                  : "No matching farms"}
              </h3>

              <p>
                {farms.length === 0
                  ? "Register your first farm to begin."
                  : "Try a different search term."}
              </p>
            </div>
          ) : (
            <div className="gf-farms-grid">
              {visibleFarms.map((farm) => (
                <article
                  key={farm.id}
                  className="gf-farm-card"
                >
                  <div className="gf-farm-card-top">
                    <div className="gf-farm-icon">
                      <Sprout size={28} />
                    </div>

                    <StatusBadge
                      variant={
                        farm.is_active
                          ? "success"
                          : "neutral"
                      }
                    >
                      {farm.is_active
                        ? "Active"
                        : "Inactive"}
                    </StatusBadge>
                  </div>

                  <div className="gf-farm-card-content">
                    <h3>{farm.name}</h3>

                    <p>
                      {farm.description ||
                        "No description provided."}
                    </p>
                  </div>

                  <div className="gf-farm-card-actions">
                    {farm.is_active && !busy && !actionOpen && (
  <Link
    to={`/fields?farmId=${encodeURIComponent(farm.id)}`}
    className="gf-fields-link"
  >
    <Layers size={16} />

    View fields
  </Link>
)}

                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={
                        busy || actionOpen
                      }
                      onClick={() =>
                        openEditForm(farm)
                      }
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
                        !farm.is_active
                      }
                      onClick={() => {
                        setEditor(null);
                        setNotice("");
                        setActionError("");

                        setConfirmFarm(farm);
                      }}
                    >
                      <Archive size={15} />

                      Deactivate
                    </Button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}