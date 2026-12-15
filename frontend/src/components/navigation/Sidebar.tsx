import {
  NavLink,
  Link,
} from "react-router";

import {
  LayoutDashboard,
  Sprout,
  Layers,
  Map,
  LogOut,
  UserCircle,
} from "lucide-react";

import {
  useAuth,
} from "../../contexts/authContext";

interface SidebarProps {
  open: boolean;
  onNavigate: () => void;
}

const navigationItems = [
  {
    label: "Dashboard",
    path: "/dashboard",
    icon: LayoutDashboard,
  },
  {
    label: "My Farms",
    path: "/farms",
    icon: Sprout,
  },
  {
    label: "Fields",
    path: "/fields",
    icon: Layers,
  },
  {
    label: "GIS Workspace",
    path: "/map",
    icon: Map,
  },
];

export function Sidebar({
  open,
  onNavigate,
}: SidebarProps) {
  const {
    user,
    signOut,
    isSigningOut,
  } = useAuth();

  return (
    <aside
      id="application-sidebar"
      className={`gf-sidebar ${
        open ? "gf-sidebar--open" : ""
      }`}
    >
      <Link
        to="/dashboard"
        className="gf-brand"
        onClick={onNavigate}
      >
        <Sprout size={30} />

        <div>
          <strong>GeoFarmX</strong>
          <span>Geospatial Intelligence</span>
        </div>
      </Link>

      <nav
        className="gf-navigation"
        aria-label="Main navigation"
      >
        <span className="gf-navigation-label">
          WORKSPACE
        </span>

        {navigationItems.map((item) => {
          const Icon = item.icon;

          return (
            <NavLink
              key={item.path}
              to={item.path}
              onClick={onNavigate}
              className={({ isActive }) =>
                `gf-navigation-link ${
                  isActive
                    ? "gf-navigation-link--active"
                    : ""
                }`
              }
            >
              <Icon size={20} />

              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="gf-sidebar-footer">
        {user && (
          <div className="gf-user-profile">
            <UserCircle size={30} />

            <div className="gf-user-information">
              <strong>
                {user.full_name}
              </strong>

              <span>
                {user.email}
              </span>
            </div>
          </div>
        )}

        <button
          type="button"
          className="gf-navigation-link gf-logout-button"
          disabled={isSigningOut}
          onClick={() => {
            void signOut();
            onNavigate();
          }}
        >
          <LogOut size={20} />

          <span>
            {isSigningOut
              ? "Signing out..."
              : "Sign out"}
          </span>
        </button>

        {import.meta.env.DEV && (
          <Link
            to="/setup"
            className="gf-setup-link"
            onClick={onNavigate}
          >
            Development setup
          </Link>
        )}
      </div>
    </aside>
  );
}