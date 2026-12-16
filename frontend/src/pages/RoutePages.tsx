import { Link } from "react-router";

import {
  LayoutDashboard,
  Sprout,
  //Layers,
  Map,
  LogIn,
  UserPlus,
  Compass,
} from "lucide-react";

import type { LucideIcon } from "lucide-react";

interface RoutePageProps {
  title: string;
  description: string;
  icon: LucideIcon;
}

function RoutePage({
  title,
  description,
  icon: Icon,
}: RoutePageProps) {
  return (
    <section className="gf-route-page">
      <div className="gf-route-card">
        <div className="gf-route-icon">
          <Icon size={36} />
        </div>

        <h2>{title}</h2>

        <p>{description}</p>

        <span className="gf-development-label">
          Implementation pending
        </span>
      </div>
    </section>
  );
}

export function DashboardPage() {
  return (
    <RoutePage
      title="Farm Intelligence Dashboard"
      description="Your registered farms, environmental observations and agricultural insights will appear here."
      icon={LayoutDashboard}
    />
  );
}

export function FarmsPage() {
  return (
    <RoutePage
      title="My Farms"
      description="Register, manage and organize your agricultural farms."
      icon={Sprout}
    />
  );
}

/*
export function FieldsPage() {
  return (
    <RoutePage
      title="Field Management"
      description="Manage agricultural fields and their geographical boundaries."
      icon={Layers}
    />
  );
}
*/

export function MapPage() {
  return (
    <RoutePage
      title="GIS Workspace"
      description="Explore agricultural locations, field boundaries and geospatial information."
      icon={Map}
    />
  );
}

export function LoginPage() {
  return (
    <>
      <RoutePage
        title="Sign in"
        description="The authentication interface will be implemented in Task 5.4."
        icon={LogIn}
      />

      <Link to="/register" className="gf-back-link">
        Create an account
      </Link>
    </>
  );
}

export function RegisterPage() {
  return (
    <>
      <RoutePage
        title="Create an account"
        description="The user registration interface will be implemented in Task 5.4."
        icon={UserPlus}
      />

      <Link to="/login" className="gf-back-link">
        Already have an account? Sign in
      </Link>
    </>
  );
}

export function NotFoundPage() {
  return (
    <div className="gf-app gf-not-found">
      <Compass size={60} />

      <h1>404</h1>

      <h2>Page not found</h2>

      <p>The requested page does not exist.</p>

      <Link
        to="/dashboard"
        className="gf-back-link"
      >
        Return to dashboard
      </Link>
    </div>
  );
}