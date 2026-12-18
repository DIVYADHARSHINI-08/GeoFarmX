import { AgricultureIntelligencePanel } from "./AgricultureIntelligencePanel";

import { FarmProfilePanel } from "./FarmProfilePanel";

import { ClimateIntelligencePanel } from "./ClimateIntelligencePanel";

import { HydrologyIntelligencePanel } from "./HydrologyIntelligencePanel";

import { SatelliteIntelligencePanel } from "./SatelliteIntelligencePanel";

import { SoilIntelligencePanel } from "./SoilIntelligencePanel";

import { WeatherIntelligencePanel } from "./WeatherIntelligencePanel";

import {
  TerrainIntelligencePanel,
} from "./TerrainIntelligencePanel";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  LocationIntelligencePanel,
} from "./LocationIntelligencePanel";

import { RefreshCw } from "lucide-react";

import { Button } from "../../components/ui/Button";

import {
  getLatestBoundary,
} from "../../api/fields";

import type {
  FieldBoundary,
} from "../../api/fields";

import { BoundaryEditor } from "./BoundaryEditor";

import { parseBoundaryGeometry } from "./geometry";

import { formatBoundaryArea } from "../fields/fieldService";

import "../../styles/gis.css";


interface FieldMapWorkspaceProps {
  farmId: string;

  field: {
    id: string;
    name: string;
  };
}


type BoundaryState =
  | {
      status: "loading";
    }
  | {
      status: "success";
      boundary: FieldBoundary | null;
    }
  | {
      status: "error";
      message: string;
    };


function formatAcres(
  value: number | string,
): string {
  if (
    typeof value === "string" &&
    value.trim() === ""
  ) {
    return "—";
  }

  const numericValue = Number(value);

  if (!Number.isFinite(numericValue)) {
    return "—";
  }

  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 4,
  }).format(numericValue);
}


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

  const activeRequest =
    useRef<AbortController | null>(null);


  useEffect(() => {
    const controller = new AbortController();

    activeRequest.current = controller;

    async function loadBoundary() {
      try {
        const boundary = await getLatestBoundary(
          farmId,
          field.id,
          controller.signal,
        );

        if (!controller.signal.aborted) {
          setState({
            status: "success",
            boundary,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({
            status: "error",
            message:
              "Unable to load the registered field boundary. Please try again.",
          });
        }
      }
    }

    void loadBoundary();

    return () => {
      controller.abort();

      if (activeRequest.current === controller) {
        activeRequest.current = null;
      }
    };
  }, [farmId, field.id, requestVersion]);


  const boundary =
    state.status === "success"
      ? state.boundary
      : null;


  const geometry = useMemo(
    () =>
      boundary?.srid === 4326
        ? parseBoundaryGeometry(boundary.geometry)
        : null,
    [boundary],
  );


  function refreshBoundary() {
    activeRequest.current?.abort();

    setState({
      status: "loading",
    });

    setRequestVersion(
      (current) => current + 1,
    );
  }


  function handleBoundarySaved(
    savedBoundary: FieldBoundary,
  ) {
    activeRequest.current?.abort();

    setState({
      status: "success",
      boundary: savedBoundary,
    });
  }


  const mappingStatus =
    state.status === "loading"
      ? "Loading"
      : state.status === "error"
        ? "Unavailable"
        : boundary && geometry
          ? "Mapped"
          : boundary
            ? "Geometry unavailable"
            : "Not mapped";


  return (
    <section className="gf-gis-workspace">

      {/* Field workspace header */}

      <div className="gf-gis-map-toolbar">
        <div>
          <h2>{field.name}</h2>

          <p>
            View, draw and register the geographical
            boundary of your agricultural field.
          </p>
        </div>

        <Button
          variant="secondary"
          size="sm"
          disabled={state.status === "loading"}
          onClick={refreshBoundary}
        >
          <RefreshCw size={16} />

          {state.status === "loading"
            ? "Loading..."
            : "Refresh boundary"}
        </Button>
      </div>


      {/* Boundary loading state */}

      {state.status === "loading" && (
        <div
          className="gf-gis-message"
          role="status"
        >
          Loading registered field boundary...
        </div>
      )}


      {/* Boundary loading error */}

      {state.status === "error" && (
        <div
          className="gf-gis-warning"
          role="alert"
        >
          {state.message}
        </div>
      )}


      {/* Unmapped field */}

      {state.status === "success" &&
        !boundary && (
          <div className="gf-gis-message">
            No geographical boundary has been
            registered for this field.

            Select Draw field boundary to register
            its location and calculate its area.
          </div>
        )}


      {/* Unsupported or invalid geometry */}

      {boundary && !geometry && (
        <div
          className="gf-gis-warning"
          role="alert"
        >
          A boundary is registered, but its geometry
          cannot currently be displayed on the map.

          Check the stored geometry and coordinate
          reference system.
        </div>
      )}


      {/* Interactive field boundary editor */}

      <BoundaryEditor
        farmId={farmId}
        fieldId={field.id}
        geometry={geometry}
        boundaryKey={
          boundary
            ? `${boundary.id}-${boundary.version}`
            : undefined
        }
        enabled={state.status === "success"}
        requestVersion={requestVersion}
        onSaved={handleBoundarySaved}
      />


      {/* Field boundary metrics */}

      <div className="gf-gis-metrics">

        <div className="gf-gis-metric">
          <span>Mapping status</span>

          <strong>{mappingStatus}</strong>
        </div>


        <div className="gf-gis-metric">
          <span>Field area (hectares)</span>

          <strong>
            {boundary
              ? formatBoundaryArea(
                  boundary.area_hectares,
                )
              : "—"}
          </strong>
        </div>


        <div className="gf-gis-metric">
          <span>Field area (acres)</span>

          <strong>
            {boundary
              ? formatAcres(
                  boundary.area_acres,
                )
              : "—"}
          </strong>
        </div>


        <div className="gf-gis-metric">
          <span>Boundary version</span>

          <strong>
            {boundary
              ? `Version ${boundary.version}`
              : "—"}
          </strong>
        </div>


        <div className="gf-gis-metric">
          <span>Coordinate reference system</span>

          <strong>
            {boundary
              ? `EPSG:${boundary.srid}`
              : "—"}
          </strong>
        </div>

      </div>

{/* Location intelligence dashboard */}

{boundary && (
  <LocationIntelligencePanel
    key={`${boundary.id}-${boundary.version}`}
    farmId={farmId}
    fieldId={field.id}
    boundaryId={boundary.id}
    boundaryVersion={boundary.version}
  />
)}

      {/* Weather Intelligence */}

      {boundary && (
        <WeatherIntelligencePanel
          key={`${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}

{boundary && (
  <SoilIntelligencePanel
    key={`${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
    farmId={farmId}
    fieldId={field.id}
    boundaryId={boundary.id}
    boundaryVersion={boundary.version}
  />
)}

{/* Terrain Intelligence dashboard */}

{boundary && (
  <TerrainIntelligencePanel
    key={`terrain-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
    farmId={farmId}
    fieldId={field.id}
    boundaryId={boundary.id}
    boundaryVersion={boundary.version}
  />
)}





      {/* Hydrological Intelligence dashboard */}

      {boundary && (
        <HydrologyIntelligencePanel
          key={`hydrology-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}


      {/* Historical Climate Intelligence dashboard */}

      {boundary && (
        <ClimateIntelligencePanel
          key={`climate-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}

      {/* Satellite Intelligence dashboard */}

      {boundary && (
        <SatelliteIntelligencePanel
          key={`satellite-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}

      {/* Agricultural Intelligence dashboard */}
      {boundary && (
        <AgricultureIntelligencePanel
          key={`agriculture-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}

      {/* Unified Farm Profile */}
      {boundary && (
        <FarmProfilePanel
          key={`profile-${farmId}-${field.id}-${boundary.id}-${boundary.version}`}
          farmId={farmId}
          fieldId={field.id}
          boundaryId={boundary.id}
          boundaryVersion={boundary.version}
        />
      )}

      {/* Geospatial measurement note */}

      {boundary && (
        <p className="gf-gis-map-note">
          Field area is calculated by PostGIS
          using the registered geographical
          boundary. This measurement should not
          be treated as a certified land survey.
        </p>
      )}

    </section>
  );
}
