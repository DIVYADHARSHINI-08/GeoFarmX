import {
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextInput } from "../components/ui/TextInput";
import { StatusBadge } from "../components/ui/StatusBadge";

import "../styles/design-system.css";


const palette = [
  {
    name: "Background",
    color: "#0B1712",
  },
  {
    name: "Surface",
    color: "#11241B",
  },
  {
    name: "Raised surface",
    color: "#19372A",
  },
  {
    name: "Primary",
    color: "#35D07F",
  },
  {
    name: "Primary soft",
    color: "#9BE9B5",
  },
  {
    name: "Text",
    color: "#F0FDF4",
  },
  {
    name: "Warning",
    color: "#EAB308",
  },
  {
    name: "Information",
    color: "#60A5FA",
  },
  {
    name: "Danger",
    color: "#F87171",
  },
];


export function DesignSystemPage() {

  const [farmName, setFarmName] = useState("");

  const [error, setError] = useState("");

  const [feedback, setFeedback] = useState("");

  function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    setFeedback("");

    if (!farmName.trim()) {

      setError("Farm name is required.");

      return;
    }

    setError("");

    setFeedback(
      `Validation successful for "${farmName.trim()}".`
    );
  }

  function handleReset() {

    setFarmName("");

    setError("");

    setFeedback("");
  }

  return (
    <main className="gf-app">

      <div className="gf-preview">

        <header className="gf-preview-header">

          <div className="gf-brand">
            GeoFarm
            <span className="gf-brand-accent">
              X
            </span>
          </div>

          <a
            href="/"
            className="gf-back-link"
          >
            Return to setup page
          </a>

        </header>

        <div className="gf-preview-heading">

          <h1>Design system</h1>

          <p>
            Reusable visual components for the
            GeoFarmX agricultural intelligence
            platform.
          </p>

        </div>

        <div className="gf-preview-grid">

          <Card>

            <h2 className="gf-preview-card-title">
              Colour palette
            </h2>

            <div className="gf-palette">

              {palette.map((colour) => (

                <div key={colour.name}>

                  <div
                    className="gf-swatch"
                    style={{
                      background: colour.color,
                    }}
                  />

                  <p className="gf-swatch-label">
                    {colour.name}
                  </p>

                  <p className="gf-swatch-label">
                    {colour.color}
                  </p>

                </div>
              ))}

            </div>

          </Card>

          <Card>

            <h2 className="gf-preview-card-title">
              Buttons
            </h2>

            <div className="gf-component-stack">

              <div className="gf-component-row">

                <Button>
                  Primary
                </Button>

                <Button variant="secondary">
                  Secondary
                </Button>

                <Button variant="ghost">
                  Ghost
                </Button>

                <Button variant="danger">
                  Destructive
                </Button>

              </div>

              <div className="gf-component-row">

                <Button size="sm">
                  Small
                </Button>

                <Button size="md">
                  Medium
                </Button>

                <Button size="lg">
                  Large
                </Button>

              </div>

              <div className="gf-component-row">

                <Button disabled>
                  Disabled
                </Button>

                <Button loading>
                  Loading
                </Button>

              </div>

            </div>

          </Card>

          <Card>

            <h2 className="gf-preview-card-title">
              Form controls
            </h2>

            <form
              className="gf-component-stack"
              onSubmit={handleSubmit}
              noValidate
            >

              <TextInput
                label="Farm name"
                placeholder="Enter farm name"
                value={farmName}
                onChange={(event) => {

                  setFarmName(event.target.value);

                  setError("");

                  setFeedback("");
                }}
                error={error}
                hint="Enter a sample name to test validation."
                maxLength={100}
                required
              />

              <div className="gf-component-row">

                <Button type="submit">
                  Validate
                </Button>

                <Button
                  variant="secondary"
                  onClick={handleReset}
                >
                  Reset
                </Button>

              </div>

              <p className="gf-feedback" aria-live="polite">
                {feedback}
              </p>

            </form>

          </Card>

          <Card>

            <h2 className="gf-preview-card-title">
              Status indicators
            </h2>

            <div className="gf-component-stack">

              <StatusBadge variant="success">
                Active field
              </StatusBadge>

              <StatusBadge variant="warning">
                Needs review
              </StatusBadge>

              <StatusBadge variant="danger">
                High risk
              </StatusBadge>

              <StatusBadge variant="info">
                Data available
              </StatusBadge>

              <StatusBadge>
                Inactive
              </StatusBadge>

            </div>

          </Card>

        </div>

      </div>

    </main>
  );
}