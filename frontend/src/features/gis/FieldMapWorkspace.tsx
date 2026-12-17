import {
  useEffect,
  useState,
} from "react";


import {
  MapPin,
  Ruler,
  Layers,
} from "lucide-react";

import {
  Button,
} from "../../components/ui/Button";

import {
  StatusBadge,
} from "../../components/ui/StatusBadge";

import {
  getLatestBoundary,
} from "../../api/fields";

import type {
  Field,
  FieldBoundary,
} from "../../api/fields";

import {
  normalizeApiError,
} from "../../api/errors";

import {
  formatBoundaryArea,
} from "../fields/fieldService";

import {
  parseBoundaryGeometry,
} from "./geometry";

import {
  MapCanvas,
} from "./MapCanvas";

interface FieldMapWorkspaceProps {
  farmId: string;

  field: Field;
}

type BoundaryState =
  | { status: "loading" }
  | {
      status: "success";
      boundary: FieldBoundary | null;
    }
  | {
      status: "error";
      message: string;
    };

export function FieldMapWorkspace({
  farmId,
  field,
}: FieldMapWorkspaceProps) {
  const [state, setState] =
    useState<BoundaryState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);

  useEffect(() => {
    const controller =
      new AbortController();

    getLatestBoundary(
      farmId,
      field.id,
      controller.signal
    )
      .then((boundary) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",
            boundary,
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
  }, [
    farmId,
    field.id,
    requestVersion,
  ]);

  const boundary =
    state.status === "success"
      ? state.boundary
      : null;

  const geometry =
    boundary?.srid === 4326
      ? parseBoundaryGeometry(
          boundary.geometry
        )
      : null;

  function refreshBoundary() {
    setState({
      status: "loading",
    });

    setRequestVersion(
      (previous) => previous + 1
    );
  }

  return (
    <section className="gf-gis-workspace">
      <div className="gf-gis-field-heading">
        <div>
          <h2>{field.name}</h2>

          <p>
            {field.description ||
              "Agricultural field workspace"}
          </p>
        </div>

        <Button
          variant="secondary"
          disabled={state.status === "loading"}
          onClick={refreshBoundary}
        >
          Refresh boundary
        </Button>
      </div>

      {state.status === "loading" && (
        <div
          className="gf-gis-message"
          role="status"
        >
          Loading field boundary...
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

      {state.status === "success" &&
        !boundary && (
          <div className="gf-gis-warning">
            No registered boundary is available
            for this field.
          </div>
        )}

      {boundary && !geometry && (
        <div
          className="gf-gis-warning"
          role="alert"
        >
          Boundary information exists, but
          its geometry could not be displayed.
        </div>
      )}

      <MapCanvas
        geometry={geometry}
        boundaryKey={
          boundary
            ? `${boundary.id}-${boundary.version}`
            : undefined
        }
      />

      <div className="gf-gis-metrics">
        <article className="gf-gis-metric">
          <MapPin size={24} />

          <span>Boundary status</span>

          <StatusBadge
            variant={
              geometry
                ? "success"
                : "neutral"
            }
          >
            {geometry
              ? "Mapped"
              : state.status === "loading"
                ? "Loading"
                : state.status === "error" ||
                    boundary
                  ? "Unavailable"
                  : "Not mapped"}
          </StatusBadge>
        </article>

        <article className="gf-gis-metric">
          <Ruler size={24} />

          <span>Registered area</span>

          <strong>
            {boundary
              ? formatBoundaryArea(
                  boundary.area_hectares
                )
              : "—"}
          </strong>
        </article>

        <article className="gf-gis-metric">
          <Layers size={24} />

          <span>Boundary version</span>

          <strong>
            {boundary?.version ?? "—"}
          </strong>
        </article>
      </div>
    </section>
  );
}