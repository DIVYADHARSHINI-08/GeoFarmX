import { useEffect, useState } from "react";

import {
  Database,
  Globe2,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Clock3,
} from "lucide-react";

import { getDatabaseHealth } from "../../services/database.service";

import type { DatabaseHealth } from "../../types/database.types";

import "./DatabaseStatus.css";


const REFRESH_INTERVAL = 30000;

const REQUEST_TIMEOUT = 12000;


export default function DatabaseStatus() {

  const [health, setHealth] =
    useState<DatabaseHealth | null>(null);

  const [loading, setLoading] = useState(true);

  const [error, setError] = useState<string | null>(null);

  const [refreshKey, setRefreshKey] = useState(0);


  useEffect(() => {

    let active = true;

    let nextCheck: number | undefined;

    let controller: AbortController | undefined;


    async function refreshStatus() {

      if (!active) {
        return;
      }

      setLoading(true);

      const request = new AbortController();

      controller = request;

      const timeout = window.setTimeout(
        () => request.abort(),
        REQUEST_TIMEOUT,
      );

      try {

        const result = await getDatabaseHealth(
          request.signal,
        );

        if (active) {
          setHealth(result);
          setError(null);
        }

      } catch {

        if (active) {

          setHealth(null);

          setError(
            "Database status could not be verified. " +
            "Check the backend connection and try again.",
          );
        }

      } finally {

        window.clearTimeout(timeout);

        if (active) {

          setLoading(false);

          nextCheck = window.setTimeout(
            () => void refreshStatus(),
            REFRESH_INTERVAL,
          );
        }
      }
    }


    nextCheck = window.setTimeout(
      () => void refreshStatus(),
      0,
    );


    return () => {

      active = false;

      controller?.abort();

      window.clearTimeout(nextCheck);
    };

  }, [refreshKey]);


  const databaseConnected =
    health?.database === "connected";

  const postgisAvailable =
    health?.postgis === "available";

  const isOperational =
    !loading && health?.status === "healthy";


  const overallLabel = loading
    ? "Checking"
    : isOperational
      ? "Operational"
      : health
        ? "Unavailable"
        : "Not verified";


  const databaseLabel = loading
    ? "Checking"
    : databaseConnected
      ? "Connected"
      : health
        ? "Unavailable"
        : "Not verified";


  const postgisLabel = loading
    ? "Checking"
    : postgisAvailable
      ? "Available"
      : health?.postgis === "unavailable"
        ? "Unavailable"
        : "Not verified";


  return (

    <section
      className="database-status"
      aria-label="Database infrastructure status"
    >

      <div className="database-status-header">

        <div className="database-status-heading">

          <div className="database-main-icon">
            <Database size={22} />
          </div>

          <div>

            <h3>Database infrastructure</h3>

            <p>PostgreSQL and PostGIS connectivity</p>

          </div>

        </div>

        <span
          className={
            `database-status-badge ${
              isOperational ? "healthy" : "pending"
            }`
          }
          aria-live="polite"
        >
          {overallLabel}
        </span>

      </div>


      <div className="database-status-grid">

        <div className="database-status-item">

          <Database size={19} />

          <h4>PostgreSQL</h4>

          <span
            className={
              `database-indicator ${
                databaseConnected && !loading
                  ? "connected"
                  : "neutral"
              }`
            }
          >

            {loading ? (
              <Clock3 size={15} />
            ) : databaseConnected ? (
              <CheckCircle2 size={15} />
            ) : (
              <AlertCircle size={15} />
            )}

            {databaseLabel}

          </span>

        </div>


        <div className="database-status-item">

          <Globe2 size={19} />

          <h4>PostGIS</h4>

          <span
            className={
              `database-indicator ${
                postgisAvailable && !loading
                  ? "connected"
                  : "neutral"
              }`
            }
          >

            {loading ? (
              <Clock3 size={15} />
            ) : postgisAvailable ? (
              <CheckCircle2 size={15} />
            ) : (
              <AlertCircle size={15} />
            )}

            {postgisLabel}

          </span>

        </div>

      </div>


      {error && (

        <div
          className="database-status-error"
          role="status"
        >
          {error}
        </div>

      )}


      <div className="database-status-footer">

        <div>

          <p>
            {health
              ? `Last checked: ${new Date(
                  health.checked_at,
                ).toLocaleString()}`
              : "Awaiting database verification"}
          </p>

          <small>Automatic refresh every 30 seconds</small>

        </div>


        <button
          type="button"
          className="database-refresh-button"
          disabled={loading}
          onClick={() => setRefreshKey(
            (previous) => previous + 1,
          )}
        >

          <RefreshCw
            size={16}
            className={loading ? "database-spinning" : ""}
          />

          {loading ? "Checking..." : "Refresh"}

        </button>

      </div>

    </section>
  );
}