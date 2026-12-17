import { Component } from "react";

import type { ReactNode } from "react";

import {
  AlertTriangle,
  RefreshCw,
} from "lucide-react";

import { Button } from "../ui/Button";

import "../../styles/route-loading.css";


interface RouteLoadBoundaryProps {
  children: ReactNode;
}


interface RouteLoadBoundaryState {
  failed: boolean;
}


export class RouteLoadBoundary extends Component<
  RouteLoadBoundaryProps,
  RouteLoadBoundaryState
> {
  constructor(props: RouteLoadBoundaryProps) {
    super(props);

    this.state = {
      failed: false,
    };
  }


  static getDerivedStateFromError():
    RouteLoadBoundaryState {
    return {
      failed: true,
    };
  }


  render() {
    if (this.state.failed) {
      return (
        <section
          className="gf-route-error"
          role="alert"
        >

          <div className="gf-route-error-icon">

            <AlertTriangle size={30} />

          </div>

          <h2>Unable to load this page</h2>

          <p>
            An unexpected error occurred while
            loading this application module.
          </p>

          <p>
            Reload the application and try again.
            Unsaved changes may be lost, and you
            may need to sign in again.
          </p>

          <Button
            onClick={() => {
              window.location.reload();
            }}
          >
            <RefreshCw size={16} />

            Reload application
          </Button>

        </section>
      );
    }

    return this.props.children;
  }
}