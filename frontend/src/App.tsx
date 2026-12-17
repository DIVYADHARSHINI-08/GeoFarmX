import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useSearchParams,
} from "react-router";

import SetupPage from "./SetupPage";

import {
  AuthProvider,
} from "./contexts/AuthProvider";

import {
  ProtectedRoute,
  GuestRoute,
} from "./routes/RouteGuards";

import {
  ApplicationLayout,
} from "./layouts/ApplicationLayout";

import {
  AuthLayout,
} from "./layouts/AuthLayout";

import {
  DesignSystemPage,
} from "./pages/DesignSystemPage";

import {
  NotFoundPage,
} from "./pages/RoutePages";

import {
  MapPage,
} from "./pages/MapPage";

import {
  FieldsPage,
} from "./pages/FieldsPage";

import {
  FarmsPage,
} from "./pages/FarmsPage";

import {
  DashboardPage,
} from "./pages/DashboardPage";
import {
  LoginPage,
  RegisterPage,
} from "./pages/AuthPages";

import "./styles/design-system.css";
import "./styles/application-layout.css";

function HomeRoute() {
  const [searchParams] = useSearchParams();

  if (
    import.meta.env.DEV &&
    searchParams.get("preview") === "design-system"
  ) {
    return <DesignSystemPage />;
  }

  return (
    <Navigate
      to="/dashboard"
      replace
    />
  );
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route
            path="/"
            element={<HomeRoute />}
          />

          <Route element={<ProtectedRoute />}>
            <Route element={<ApplicationLayout />}>
              <Route
                path="/dashboard"
                element={<DashboardPage />}
              />

              <Route
                path="/farms"
                element={<FarmsPage />}
              />

              <Route
                path="/fields"
                element={<FieldsPage />}
              />

              <Route
                path="/map"
                element={<MapPage />}
              />
            </Route>
          </Route>

          <Route element={<GuestRoute />}>
            <Route element={<AuthLayout />}>
              <Route
                path="/login"
                element={<LoginPage />}
              />

              <Route
                path="/register"
                element={<RegisterPage />}
              />
            </Route>
          </Route>

          {import.meta.env.DEV && (
            <>
              <Route
                path="/setup"
                element={<SetupPage />}
              />

              <Route
                path="/design-system"
                element={<DesignSystemPage />}
              />
            </>
          )}

          <Route
            path="*"
            element={<NotFoundPage />}
          />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;