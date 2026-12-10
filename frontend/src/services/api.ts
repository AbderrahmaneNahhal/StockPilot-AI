import type { ServiceState } from "../types/system";

export const apiBaseUrl = (
  import.meta.env.VITE_API_BASE_URL || "/api/v1"
).replace(/\/$/, "");

export async function documentCapability(signal: AbortSignal): Promise<string> {
  const response = await fetch(`${apiBaseUrl}/capabilities`, { signal, cache: "no-store" });
  if (!response.ok) return "disabled";
  const { documents } = await response.json();
  return ["ready", "paused", "worker_unavailable", "schema_unavailable"].includes(documents) ? documents : "disabled";
}

export async function checkService(
  endpoint: "health" | "ready",
  signal: AbortSignal,
): Promise<ServiceState> {
  const response = await fetch(`${apiBaseUrl}/${endpoint}`, {
    signal,
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) return "down";
  const body: unknown = await response.json();
  if (typeof body !== "object" || body === null) return "down";
  if (endpoint === "health")
    return "status" in body &&
      body.status === "ok" &&
      "service" in body &&
      body.service === "stockpilot-api"
      ? "up"
      : "down";
  return "status" in body &&
    body.status === "ready" &&
    "database" in body &&
    body.database === "up"
    ? "up"
    : "down";
}
