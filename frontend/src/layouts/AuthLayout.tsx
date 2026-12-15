import { Link, Outlet } from "react-router";

import { Sprout, ArrowLeft } from "lucide-react";

export function AuthLayout() {
  return (
    <div className="gf-app gf-auth-layout">
      <div className="gf-auth-brand">
        <Sprout size={44} />

        <h1>GeoFarmX</h1>

        <p>Intelligence rooted in the land.</p>
      </div>

      <main className="gf-auth-content">
        <Outlet />

        <Link
          to="/dashboard"
          className="gf-back-link"
        >
          <ArrowLeft size={16} />
          Back to dashboard
        </Link>
      </main>
    </div>
  );
}