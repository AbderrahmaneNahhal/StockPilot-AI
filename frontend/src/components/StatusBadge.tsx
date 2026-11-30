import type { ServiceState } from "../types/system";

export function StatusBadge({
  state,
  label,
}: {
  state: ServiceState;
  label?: string;
}) {
  return (
    <span className={`status-badge status-${state}`}>
      <span className="status-dot" />
      {label ||
        { checking: "Vérification…", up: "Disponible", down: "Indisponible" }[
          state
        ]}
    </span>
  );
}
