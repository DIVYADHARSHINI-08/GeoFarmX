import {
  useEffect,
  useState,
} from "react";

import {
  Link,
  useSearchParams,
} from "react-router";

import { Sprout } from "lucide-react";

import {
  Button,
} from "../components/ui/Button";

import {
  listFarms,
} from "../api/farms";

import type {
  Farm,
} from "../api/farms";

import {
  normalizeApiError,
} from "../api/errors";

import {
  FieldWorkspace,
} from "../features/fields/FieldWorkspace";

import "../styles/farms.css";
import "../styles/fields.css";

type FarmSelectionState =
  | { status: "loading" }
  | {
      status: "success";
      farms: Farm[];
    }
  | {
      status: "error";
      message: string;
    };

export function FieldsPage() {
  const [searchParams, setSearchParams] =
    useSearchParams();

  const [state, setState] =
    useState<FarmSelectionState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);

  const [busy, setBusy] =
    useState(false);

  useEffect(() => {
    const controller =
      new AbortController();

    listFarms(controller.signal)
      .then((farms) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",

            farms: farms.filter(
              (farm) => farm.is_active
            ),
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

  const farms =
    state.status === "success"
      ? state.farms
      : [];

  const selectedFarmId =
    searchParams.get("farmId") ??
    farms[0]?.id ??
    "";

  const selectedFarm =
    farms.find(
      (farm) =>
        farm.id === selectedFarmId
    );

  return (
    <section className="gf-farms-page">
      <div className="gf-farms-heading">
        <div>
          <h2>Field Management</h2>

          <p>
            Register and manage agricultural
            fields within your farms.
          </p>
        </div>

        <Link
          to="/farms"
          className="gf-fields-link"
        >
          Back to My Farms
        </Link>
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
          <p>{state.message}</p>

          <Button
            variant="secondary"
            onClick={() => {
              setState({
                status: "loading",
              });

              setRequestVersion(
                (previous) =>
                  previous + 1
              );
            }}
          >
            Try again
          </Button>
        </div>
      )}

      {state.status === "success" &&
        farms.length === 0 && (
          <div className="gf-farms-empty">
            <Sprout size={42} />

            <h3>No active farms</h3>

            <p>
              Register a farm before
              creating agricultural fields.
            </p>

            <Link
              to="/farms"
              className="gf-fields-link"
            >
              Open farm management
            </Link>
          </div>
        )}

      {farms.length > 0 && (
        <>
          <div className="gf-field-selector">
            <label htmlFor="farm-selector">
              Select farm
            </label>

            <select
              id="farm-selector"
              value={selectedFarm?.id ?? ""}
              disabled={busy}
              onChange={(event) =>
                setSearchParams({
                  farmId: event.target.value,
                })
              }
            >
              <option value="">
                Select a farm
              </option>

              {farms.map((farm) => (
                <option
                  key={farm.id}
                  value={farm.id}
                >
                  {farm.name}
                </option>
              ))}
            </select>
          </div>

          {!selectedFarm && (
            <div
              className="gf-farms-empty"
              role="status"
            >
              Please select an accessible farm.
            </div>
          )}

          {selectedFarm && (
            <FieldWorkspace
              key={selectedFarm.id}
              farmId={selectedFarm.id}
              farmName={selectedFarm.name}
              onBusyChange={setBusy}
            />
          )}
        </>
      )}
    </section>
  );
}