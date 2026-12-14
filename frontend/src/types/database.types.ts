export interface DatabaseHealth {
  status: "healthy" | "unavailable";

  database: "connected" | "unavailable";

  postgis: "available" | "unavailable" | "unknown";

  checked_at: string;
}