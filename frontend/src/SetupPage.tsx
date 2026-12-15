
import {
  Sprout,
  Satellite,
  Globe2,
  BrainCircuit,
 // CheckCircle2,
  ArrowUpRight,
  Layers3,
  CloudSun,
  Database
} from 'lucide-react'
import DatabaseStatus from "./components/system/DatabaseStatus";
<DatabaseStatus />
import './App.css'
import { environment } from "./config/environment";
import SystemStatus from "./components/system/SystemStatus";

const features = [
  {
    icon: Satellite,
    title: 'Remote Sensing',
    description:
      'Satellite-based agricultural monitoring and vegetation analysis.'
  },
  {
    icon: Globe2,
    title: 'Geospatial GIS',
    description:
      'Interactive field mapping and geographical intelligence.'
  },
  {
    icon: BrainCircuit,
    title: 'Artificial Intelligence',
    description:
      'Explainable agricultural analytics and decision support.'
  },
  {
    icon: CloudSun,
    title: 'Environmental Intelligence',
    description:
      'Integrated weather, climate, soil and water information.'
  },
  {
    icon: Database,
    title: 'Data Fusion',
    description:
      'Multi-source environmental data and unified farm profiles.'
  },
  {
    icon: Layers3,
    title: 'Intelligent Assistance',
    description:
      'Evidence-grounded agricultural insights and recommendations.'
  }
]

function App() {
  return (
    <div className="app">

      <div className="background-glow" />

      {/* Navigation */}

      <header className="navbar">

        <div className="brand">

          <div className="brand-icon">
            <img
              src="/geofarmx.svg"
              alt="GeoFarmX logo"
              className="brand-logo"
            />
          </div>

          <div className="brand-text">
            GeoFarm<span>X</span>
            <small>GEOSPATIAL INTELLIGENCE</small>
          </div>

        </div>

        <div className="environment-badge"
        title={environment.apiBaseUrl}
data-environment={environment.appEnvironment}>
          
          <span className="status-dot" />
          Development Environment
        </div>

      </header>

      {/* Main hero section */}

      <main className="main-content">

        <section className="hero">

          <div className="hero-badge">
            <Sprout size={16} />
            NEXT-GENERATION PRECISION AGRICULTURE
          </div>

          <h1>
            Intelligence rooted
            <br />
            <span>in the land.</span>
          </h1>

          <p className="hero-description">
            Connecting geospatial science, environmental analytics
            and artificial intelligence to support informed
            agricultural decision-making.
          </p>

          <div className="hero-status">
          {/*
            <CheckCircle2 size={21} />

            <div>
              <strong>Frontend initialized successfully</strong>
              <small>React + TypeScript + Vite</small>
            </div> */}

          </div>
          <SystemStatus />

        </section>

        {/* Planned project capabilities */}

        <section className="features-section">

          <div className="section-heading">

            <div>
              <span className="section-label">
                PROJECT CAPABILITIES
              </span>

              <h2>
                The future of agricultural intelligence
              </h2>
            </div>

            <span className="planned-label">
              Planned modules
            </span>

          </div>

          <div className="features-grid">

            {features.map((feature) => {

              const Icon = feature.icon

              return (

                <article
                  className="feature-card"
                  key={feature.title}
                >

                  <div className="feature-top">

                    <div className="feature-icon">
                      <Icon size={24} />
                    </div>

                    <ArrowUpRight
                      size={19}
                      className="feature-arrow"
                    />

                  </div>

                  <h3>{feature.title}</h3>

                  <p>{feature.description}</p>

                  <span className="feature-status">
                    Planned
                  </span>

                </article>
              )
            })}

          </div>

        </section>

      </main>

      {/* Footer */}

      <footer className="footer">

        <div>

          <strong>GeoFarmX</strong>

          <p>
            An AI-Driven Geospatial Decision Support
            Platform for Precision Agriculture
          </p>

        </div>

        <div className="footer-right">

          <span>Saveetha Engineering College</span>

          <small>
            Final Year Engineering Project
          </small>

        </div>

      </footer>

    </div>
  )
}

export default App
