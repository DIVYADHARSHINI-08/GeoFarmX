import { useState } from "react";

import {
  Outlet,
  useLocation,
} from "react-router";

import { Menu, X } from "lucide-react";

import { Sidebar } from "../components/navigation/Sidebar";

const pageTitles: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/farms": "My Farms",
  "/fields": "Fields",
  "/map": "GIS Workspace",
};

export function ApplicationLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const location = useLocation();

  const pageTitle =
    pageTitles[location.pathname] ?? "GeoFarmX";

  return (
    <div className="gf-app gf-application">
      <Sidebar
        open={sidebarOpen}
        onNavigate={() => setSidebarOpen(false)}
      />

      <div className="gf-main-layout">
        <header className="gf-topbar">
          <div className="gf-topbar-left">
            <button
              type="button"
              className="gf-menu-button"
              aria-label={
                sidebarOpen
                  ? "Close navigation"
                  : "Open navigation"
              }
              aria-expanded={sidebarOpen}
              aria-controls="application-sidebar"
              onClick={() =>
                setSidebarOpen((previous) => !previous)
              }
            >
              {sidebarOpen ? <X /> : <Menu />}
            </button>

            <h1>{pageTitle}</h1>
          </div>
        </header>

        <main className="gf-page-content">
          <Outlet />
        </main>

        <footer className="gf-app-footer">
          GeoFarmX — Precision Agriculture Intelligence
        </footer>
      </div>
    </div>
  );
}