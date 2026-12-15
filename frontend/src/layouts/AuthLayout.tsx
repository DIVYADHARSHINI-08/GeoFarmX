import { Outlet } from "react-router";

import { Sprout } from "lucide-react";

import "../styles/authentication.css";

export function AuthLayout() {
  return (
    <div className="gf-app gf-auth-layout">
      <header className="gf-auth-brand">
        <Sprout size={44} />

        <h1>GeoFarmX</h1>

        <p>
          Intelligence rooted in the land.
        </p>
      </header>

      <main className="gf-auth-content">
        <Outlet />
      </main>

      <footer className="gf-auth-footer">
        GeoFarmX — Precision Agriculture
        Intelligence
      </footer>
    </div>
  );
}