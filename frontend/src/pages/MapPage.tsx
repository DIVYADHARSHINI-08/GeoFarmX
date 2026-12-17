import {
  useEffect,
  useState,
} from "react";

import {
  Link,
  useSearchParams,
} from "react-router";

import {
  listFarms,
} from "../api/farms";

import type {
  Farm,
} from "../api/farms";

import {
  listFields,
} from "../api/fields";

import type {
  Field,
} from "../api/fields";

import {
  normalizeApiError,
} from "../api/errors";

import {
  Button,
} from "../components/ui/Button";

import {
  MapCanvas,
} from "../features/gis/MapCanvas";

import {
  FieldMapWorkspace,
} from "../features/gis/FieldMapWorkspace";

import "../styles/farms.css";
import "../styles/fields.css";
import "../styles/gis.css";

type LoadState<T> =
  | { status: "loading" }
  | {
      status: "success";
      records: T[];
    }
  | {
      status: "error";
      message: string;
    };

interface FarmMapProps {
  farm: Farm;
}

function FarmMap({
  farm,
}: FarmMapProps) {
  const [searchParams, setSearchParams] =
    useSearchParams();

  const [state, setState] =
    useState<LoadState<Field>>({
      status: "loading",
    });

  const [retry, setRetry] =
    useState(0);

  useEffect(() => {
    const controller =
      new AbortController();

    listFields(
      farm.id,
      controller.signal
    )
      .then((fields) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",

            records: fields.filter(
              (field) => field.is_active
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
  }, [farm.id, retry]);

  const fields =
    state.status === "success"
      ? state.records
      : [];

  const selectedFieldId =
    searchParams.get("fieldId") ??
    fields[0]?.id ??
    "";

  const selectedField =
    fields.find(
      (field) =>
        field.id === selectedFieldId
    );

  return (
    <>
      <div className="gf-field-selector">
        <label htmlFor="gis-field-selector">
          Select field
        </label>

        <select
          id="gis-field-selector"
          value={selectedField?.id ?? ""}
          disabled={
            state.status !== "success"
          }
          onChange={(event) =>
            setSearchParams({
              farmId: farm.id,

              fieldId: event.target.value,
            })
          }
        >
          <option value="">
            Select a field
          </option>

          {fields.map((field) => (
            <option
              key={field.id}
              value={field.id}
            >
              {field.name}
            </option>
          ))}
        </select>

        {state.status === "loading" && (
          <p role="status">
            Loading fields...
          </p>
        )}

        {state.status === "error" && (
          <>
            <p role="alert">
              {state.message}
            </p>

            <Button
              variant="secondary"
              onClick={() => {
                setState({
                  status: "loading",
                });

                setRetry(
                  (previous) =>
                    previous + 1
                );
              }}
            >
              Retry
            </Button>
          </>
        )}

        {state.status === "success" &&
          fields.length === 0 && (
            <Link
              to={`/fields?farmId=${encodeURIComponent(farm.id)}`}
              className="gf-fields-link"
            >
              Register a field
            </Link>
          )}
      </div>

      {selectedField ? (
        <FieldMapWorkspace
          key={selectedField.id}
          farmId={farm.id}
          field={selectedField}
        />
      ) : (
        <MapCanvas geometry={null} />
      )}
    </>
  );
}

export function MapPage() {
  const [searchParams, setSearchParams] =
    useSearchParams();

  const [state, setState] =
    useState<LoadState<Farm>>({
      status: "loading",
    });

  const [retry, setRetry] =
    useState(0);

  useEffect(() => {
    const controller =
      new AbortController();

    listFarms(controller.signal)
      .then((farms) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",

            records: farms.filter(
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
  }, [retry]);

  const farms =
    state.status === "success"
      ? state.records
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
    <section className="gf-gis-page">
      <div className="gf-farms-heading">
        <div>
          <h2>GIS Workspace</h2>

          <p>
            Explore agricultural locations
            and registered field boundaries.
          </p>
        </div>

        <Link
          to="/fields"
          className="gf-fields-link"
        >
          Field management
        </Link>
      </div>

      <div className="gf-field-selector">
        <label htmlFor="gis-farm-selector">
          Select farm
        </label>

        <select
          id="gis-farm-selector"
          value={selectedFarm?.id ?? ""}
          disabled={
            state.status !== "success"
          }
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

        {state.status === "loading" && (
          <p role="status">
            Loading farms...
          </p>
        )}

        {state.status === "error" && (
          <>
            <p role="alert">
              {state.message}
            </p>

            <Button
              variant="secondary"
              onClick={() => {
                setState({
                  status: "loading",
                });

                setRetry(
                  (previous) =>
                    previous + 1
                );
              }}
            >
              Retry
            </Button>
          </>
        )}

        {state.status === "success" &&
          farms.length === 0 && (
            <Link
              to="/farms"
              className="gf-fields-link"
            >
              Register a farm
            </Link>
          )}
      </div>

      {selectedFarm ? (
        <FarmMap
          key={selectedFarm.id}
          farm={selectedFarm}
        />
      ) : (
        <MapCanvas geometry={null} />
      )}
    </section>
  );
}