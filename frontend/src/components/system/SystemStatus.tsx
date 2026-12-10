/**
 * GeoFarmX System Connectivity Component
 */

import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Code2,
  Layers3,
  LoaderCircle,
  RefreshCw,
  Server,
} from "lucide-react";

import { useSystemStatus } from "../../hooks/useSystemStatus";

import "./SystemStatus.css";


export default function SystemStatus() {

  const {
    status,
    health,
    info,
    error,
    lastChecked,
    isRefreshing,
    refresh,
  } = useSystemStatus();


  const isOnline = status === "online";

  const isChecking = status === "checking";

  const lastCheckedLabel = lastChecked
    ? new Date(lastChecked).toLocaleTimeString(
        [],
        {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        }
      )
    : "Not connected yet";


  const statusTitle = isChecking
    ? "Connecting to GeoFarmX"
    : isOnline
      ? "Backend connected successfully"
      : "Backend connection unavailable";


  const statusDescription = isChecking
    ? "Establishing communication with the API."
    : isOnline
      ? "React + FastAPI REST API"
      : "Check the backend server and try again.";


  return (

    <section
      className={`gfx-system-card gfx-system-${status}`}
      aria-label="GeoFarmX system status"
      aria-busy={isRefreshing}
    >

      <div className="gfx-system-header">

        <div className="gfx-system-icon">
          {isChecking ? (
            <LoaderCircle
              size={25}
              className="gfx-spin"
            />
          ) : isOnline ? (
            <Server size={25} />
          ) : (
            <AlertTriangle size={25} />
          )}
        </div>


        <div
          className="gfx-system-heading"
          aria-live="polite"
        >
          <h3>{statusTitle}</h3>
          <p>{statusDescription}</p>
        </div>


        <div
          className={`gfx-status-badge gfx-badge-${status}`}
        >
          <span className="gfx-status-dot" />

          {isChecking
            ? "Checking"
            : isOnline
              ? "Online"
              : "Offline"}
        </div>

      </div>


      {error && (
        <div
          className="gfx-system-error"
          role="alert"
        >
          <AlertTriangle size={17} />
          <span>{error}</span>
        </div>
      )}


      <div className="gfx-system-metrics">

        <div className="gfx-system-metric">

          <div className="gfx-metric-label">
            <Code2 size={15} />
            API Version
          </div>

          <strong>
            {isOnline && health
              ? `v${health.version}`
              : "—"}
          </strong>

        </div>


        <div className="gfx-system-metric">

          <div className="gfx-metric-label">
            <Layers3 size={15} />
            Planned Modules
          </div>

          <strong>
            {isOnline && info
              ? info.planned_modules.length
              : "—"}
          </strong>

        </div>


        <div className="gfx-system-metric">

          <div className="gfx-metric-label">
            <Activity size={15} />
            Health Status
          </div>

          <strong>
            {isOnline && health
              ? "Healthy"
              : isChecking
                ? "Checking"
                : "Unavailable"}
          </strong>

        </div>

      </div>


      {isOnline && info && (

        <details className="gfx-system-details">

          <summary>
            <CheckCircle2 size={15} />
            Application information
          </summary>

          <div className="gfx-application-info">

            <strong>{info.name}</strong>

            <p>{info.description}</p>

            <span>{info.institution}</span>

            <span>
              {info.project_type}
              {" · "}
              {info.academic_phase}
            </span>

            <span>
              Status: {info.development_status}
            </span>

            <details className="gfx-module-details">

              <summary>
                View planned modules
              </summary>

              <ol>
                {info.planned_modules.map((module) => (
                  <li key={module}>{module}</li>
                ))}
              </ol>

            </details>

          </div>

        </details>

      )}


      <div className="gfx-system-footer">

        <div className="gfx-last-checked">

          <Clock3 size={14} />

          <div>
            <span>Last successful check</span>
            <strong>{lastCheckedLabel}</strong>
          </div>

        </div>


        <button
          type="button"
          className="gfx-retry-button"
          onClick={() => void refresh()}
          disabled={isRefreshing}
        >

          <RefreshCw
            size={15}
            className={
              isRefreshing ? "gfx-spin" : ""
            }
          />

          <span>
            {isRefreshing
              ? "Checking..."
              : "Refresh"}
          </span>

        </button>

      </div>

      <p className="gfx-auto-refresh">
        Automatic health checks every 30 seconds
      </p>

    </section>
  );
}