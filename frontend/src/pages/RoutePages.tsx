import { Link } from "react-router";

import { Compass } from "lucide-react";

export function NotFoundPage() {
  return (
    <div className="gf-app gf-not-found">
      <Compass size={60} />

      <h1>404</h1>

      <h2>Page not found</h2>

      <p>
        The requested page does not exist.
      </p>

      <Link
        to="/dashboard"
        className="gf-back-link"
      >
        Return to dashboard
      </Link>
    </div>
  );
}