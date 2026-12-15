import {
  useEffect,
  useState,
} from "react";

import { Link } from "react-router";

import {
  Sprout,
  Layers,
  MapPin,
  Ruler,
  RefreshCw,
  AlertCircle,
} from "lucide-react";

import {
  useAuth,
} from "../contexts/authContext";

import {
  normalizeApiError,
} from "../api/errors";

import {
  getDashboardData,
} from "../features/dashboard/dashboardService";

import type {
  DashboardData,
} from "../features/dashboard/dashboardService";

import "../styles/dashboard.css";

type DashboardState =
  | { status: "loading" }
  | {
      status: "success";
      data: DashboardData;
    }
  | {
      status: "error";
      message: string;
    };

const areaFormatter = new Intl.NumberFormat(
  undefined,
  {
    maximumFractionDigits: 4,
  }
);

export function DashboardPage() {
  const { user } = useAuth();

  const [state, setState] =
    useState<DashboardState>({
      status: "loading",
    });

  const [requestVersion, setRequestVersion] =
    useState(0);

  useEffect(() => {
    const controller =
      new AbortController();

    getDashboardData(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setState({
            status: "success",
            data,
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

  function refreshDashboard() {
    setState({ status: "loading" });

    setRequestVersion(
      (previous) => previous + 1
    );
  }

  const data =
    state.status === "success"
      ? state.data
      : null;

  const metrics = [
    {
      title: "Registered farms",
      value: data?.farmCount ?? "—",
      icon: Sprout,
    },
    {
      title: "Registered fields",
      value: data?.fieldCount ?? "—",
      icon: Layers,
    },
    {
      title: "Mapped fields",
      value: data?.mappedFieldCount ?? "—",
      icon: MapPin,
    },
    {
      title: "Mapped area",
      value:
        data && data.mappedFieldCount > 0
          ? `${areaFormatter.format(
              data.totalAreaHectares
            )} ha`
          : "—",
      icon: Ruler,
    },
  ];

  const visibleFarms = data
    ? [...data.farms]
        .sort((first, second) =>
          first.farm.name.localeCompare(
            second.farm.name
          )
        )
        .slice(0, 5)
    : [];

  return (
    <section className="gf-dashboard">
      <div className="gf-dashboard-heading">
        <div>
          <h2>
            Welcome, {user?.full_name ?? "Farmer"}
          </h2>

          <p>
            Monitor your registered farms,
            fields and geographical coverage.
          </p>
        </div>

        <button
          type="button"
          className="gf-dashboard-refresh"
          disabled={state.status === "loading"}
          onClick={refreshDashboard}
        >
          <RefreshCw size={16} />

          Refresh data
        </button>
      </div>

      <div className="gf-dashboard-metrics">
        {metrics.map((metric) => {
          const Icon = metric.icon;

          return (
            <article
              className="gf-metric-card"
              key={metric.title}
            >
              <div className="gf-metric-icon">
                <Icon size={24} />
              </div>

              <strong>{metric.value}</strong>

              <span>{metric.title}</span>
            </article>
          );
        })}
      </div>

      {state.status === "loading" && (
        <div
          className="gf-dashboard-panel"
          role="status"
        >
          Loading farm information...
        </div>
      )}

      {state.status === "error" && (
        <div
          className="gf-dashboard-panel gf-dashboard-error"
          role="alert"
        >
          <AlertCircle size={24} />

          <p>{state.message}</p>

          <button
            type="button"
            className="gf-dashboard-refresh"
            onClick={refreshDashboard}
          >
            Try again
          </button>
        </div>
      )}

      {data && (
        <>
          <div className="gf-dashboard-panel">
            <div className="gf-panel-heading">
              <div>
                <h3>Farm overview</h3>

                <p>
                  Your registered agricultural farms
                </p>
              </div>

              <Link
                to="/farms"
                className="gf-dashboard-link"
              >
                View farms
              </Link>
            </div>

            {data.farmCount === 0 ? (
              <div className="gf-dashboard-empty">
                <Sprout size={40} />

                <h3>No registered farms</h3>

                <p>
                  Farm information will appear
                  after you register your first farm.
                </p>
              </div>
            ) : (
              <div className="gf-farm-list">
                {visibleFarms.map(
                  ({ farm, fields }) => (
                    <article
                      key={farm.id}
                      className="gf-farm-row"
                    >
                      <div className="gf-metric-icon">
                        <Sprout size={22} />
                      </div>

                      <div className="gf-farm-information">
                        <h4>{farm.name}</h4>

                        <p>
                          {fields.length} fields ·{" "}
                          {
                            fields.filter(
                              (item) =>
                                item.boundary !== null
                            ).length
                          }{" "}
                          mapped
                        </p>
                      </div>
                    </article>
                  )
                )}
              </div>
            )}

            {data.farmCount > 5 && (
              <p className="gf-dashboard-muted">
                Showing 5 of {data.farmCount} farms.
              </p>
            )}
          </div>

          <p className="gf-dashboard-muted">
            Updated:{" "}
            {new Date(
              data.loadedAt
            ).toLocaleString()}
            {" · "}
            Mapped area uses the latest
            registered field boundaries.
          </p>
        </>
      )}

      <section className="gf-dashboard-panel">
        <div className="gf-panel-heading">
          <div>
            <h3>Agricultural intelligence</h3>

            <p>
              Environmental and analytical
              services are not connected yet.
            </p>
          </div>
        </div>

        <div className="gf-intelligence-grid">
          {[
            "Satellite monitoring",
            "Weather intelligence",
            "Soil intelligence",
            "AI decision support",
          ].map((module) => (
            <div
              key={module}
              className="gf-intelligence-item"
            >
              <strong>{module}</strong>

              <span>Not available yet</span>
            </div>
          ))}
        </div>
      </section>
    </section>
  );
}