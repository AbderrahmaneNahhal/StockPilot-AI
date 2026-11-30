export type ServiceState = "checking" | "up" | "down";

export interface SystemStatus {
  api: ServiceState;
  database: ServiceState;
  checkedAt: Date | null;
}
