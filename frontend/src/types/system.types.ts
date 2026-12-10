/**
 * GeoFarmX System API Type Definitions
 */

export interface HealthResponse {
  status: "healthy";
  application: string;
  version: string;
  timestamp: string;
}

export interface ApplicationInfoResponse {
  name: string;
  version: string;
  description: string;
  institution: string;
  project_type: string;
  academic_phase: string;
  development_status: string;
  planned_modules: string[];
}

export type ConnectionStatus =
  | "checking"
  | "online"
  | "offline";

export interface SystemState {
  status: ConnectionStatus;
  health: HealthResponse | null;
  info: ApplicationInfoResponse | null;
  error: string | null;
  lastChecked: string | null;
  isRefreshing: boolean;
}