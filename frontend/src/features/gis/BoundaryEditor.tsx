import { useRef, useState } from "react";

import { isAxiosError } from "axios";

import { Button } from "../../components/ui/Button";

import {
  createDrawnBoundary,
} from "../../api/fields";

import type {
  FieldBoundary,
} from "../../api/fields";

import { MapCanvas } from "./MapCanvas";

import { DraftLayer } from "./DraftLayer";

import {
  MAX_DRAFT_VERTICES,
  validateDraft,
} from "./drawing";

import type { DraftPoint } from "./drawing";

import type { BoundaryGeometry } from "./geometry";

import "../../styles/boundary-editor.css";

interface BoundaryEditorProps {
  farmId: string;
  fieldId: string;
  geometry: BoundaryGeometry | null;
  boundaryKey?: string;
  enabled: boolean;
  requestVersion: number;
  onSaved: (boundary: FieldBoundary) => void;
}

export function BoundaryEditor({
  farmId,
  fieldId,
  geometry,
  boundaryKey,
  enabled,
  requestVersion,
  onSaved,
}: BoundaryEditorProps) {
  const [drawing, setDrawing] = useState(false);

  const [vertices, setVertices] =
    useState<DraftPoint[]>([]);

  const [saving, setSaving] = useState(false);

  const [error, setError] =
    useState<string | null>(null);

  const [notice, setNotice] =
    useState<string | null>(null);

  const [blockedAt, setBlockedAt] =
    useState<number | null>(null);

  const saveLock = useRef(false);

  const validation = validateDraft(vertices);

  const refreshRequired =
    blockedAt === requestVersion;

  function startDrawing() {
    setVertices([]);
    setError(null);
    setNotice(null);
    setDrawing(true);
  }

  function cancelDrawing() {
    setVertices([]);
    setDrawing(false);
    setError(null);
  }

  function addVertex(point: DraftPoint) {
    setVertices((current) => {
      if (current.length >= MAX_DRAFT_VERTICES) {
        return current;
      }

      return [...current, point];
    });
  }

  function moveVertex(
    index: number,
    point: DraftPoint,
  ) {
    setVertices((current) =>
      current.map((vertex, vertexIndex) =>
        vertexIndex === index ? point : vertex,
      ),
    );
  }

  function undoVertex() {
    setVertices((current) => current.slice(0, -1));
    setError(null);
  }

  function clearVertices() {
    setVertices([]);
    setError(null);
  }

  async function saveBoundary() {
    if (
      saveLock.current ||
      !enabled ||
      refreshRequired ||
      !validation.geometry
    ) {
      return;
    }

    saveLock.current = true;
    setSaving(true);
    setError(null);
    setNotice(null);

    try {
      const boundary = await createDrawnBoundary(
        farmId,
        fieldId,
        {
          geometry: validation.geometry,
          source: "drawn",
        },
      );

      onSaved(boundary);

      setDrawing(false);
      setVertices([]);
      setBlockedAt(null);

      setNotice(
        `Boundary version ${boundary.version} registered successfully.`,
      );
    } catch (requestError) {
      const status = isAxiosError(requestError)
        ? requestError.response?.status
        : undefined;

      if (status === 422 || status === 400) {
        setError(
          "The server rejected the boundary. Check its shape, overlapping edges and coordinates.",
        );
      } else if (status === 401) {
        setError(
          "Your session has expired. Please sign in again.",
        );
      } else if (status === 403 || status === 404) {
        setError(
          "The selected field is unavailable or you do not have permission to modify it.",
        );
      } else {
        setBlockedAt(requestVersion);

        setError(
          "The save result could not be confirmed. Refresh the registered boundary before attempting another save.",
        );
      }
    } finally {
      saveLock.current = false;
      setSaving(false);
    }
  }

  return (
    <div className="gf-boundary-editor">
      <section className="gf-boundary-toolbar">
        <div>
          <h3>Field boundary registration</h3>

          <p>
            Draw and register the geographical
            boundary of your agricultural field.
          </p>
        </div>

        {!drawing && (
          <Button
            disabled={!enabled || refreshRequired}
            onClick={startDrawing}
          >
            {geometry
              ? "Draw new boundary version"
              : "Draw field boundary"}
          </Button>
        )}
      </section>

      {notice && (
        <div
          className="gf-boundary-success"
          role="status"
        >
          {notice}
        </div>
      )}

      {refreshRequired && (
        <div className="gf-boundary-warning">
          Refresh the registered boundary and review
          its version before saving again.
        </div>
      )}

      {drawing && (
        <section className="gf-boundary-controls">
          <div className="gf-boundary-instructions">
            <strong>Drawing mode active</strong>

            <p>
              Click the map to add points. Drag a point
              to adjust its location. Add at least
              three points to form a polygon.
            </p>

            <small>
              Unsaved changes will be lost when
              switching fields or leaving this page.
            </small>
          </div>

          <div className="gf-boundary-actions">
            <span className="gf-boundary-count">
              {vertices.length} vertices
            </span>

            <Button
              variant="secondary"
              size="sm"
              disabled={saving || vertices.length === 0}
              onClick={undoVertex}
            >
              Undo
            </Button>

            <Button
              variant="secondary"
              size="sm"
              disabled={saving || vertices.length === 0}
              onClick={clearVertices}
            >
              Clear
            </Button>

            <Button
              variant="ghost"
              size="sm"
              disabled={saving}
              onClick={cancelDrawing}
            >
              Cancel
            </Button>

            <Button
              size="sm"
              disabled={
                saving ||
                !enabled ||
                refreshRequired ||
                !validation.geometry
              }
              onClick={saveBoundary}
            >
              {saving ? "Saving..." : "Save boundary"}
            </Button>
          </div>

          {validation.error && (
            <p className="gf-boundary-validation">
              {validation.error}
            </p>
          )}

          {validation.geometry && (
            <p className="gf-boundary-ready">
              Basic geometry checks passed.
              Saving will create a new boundary version.
            </p>
          )}
        </section>
      )}

      {error && (
        <div
          className="gf-boundary-error"
          role="alert"
        >
          {error}
        </div>
      )}

      <MapCanvas
        geometry={geometry}
        boundaryKey={boundaryKey}
      >
        {drawing && (
          <DraftLayer
            vertices={vertices}
            disabled={saving || !enabled}
            onAddVertex={addVertex}
            onMoveVertex={moveVertex}
          />
        )}
      </MapCanvas>
    </div>
  );
}