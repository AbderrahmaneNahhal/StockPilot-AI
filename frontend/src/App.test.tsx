import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Workspace as App } from "./App";
vi.mock("./features/auth/SessionContext", () => ({
  useSession: () => ({
    user: {
      id: "admin-test",
      username: "admin",
      display_name: "Administrateur fictif",
      role: "ADMIN",
    },
    loading: false,
    error: "",
    retry: vi.fn(),
  }),
  SessionProvider: ({ children }: { children: unknown }) => children,
}));

describe("État réel des services", () => {
  it("distingue une API disponible et une base indisponible", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => ({
        ok: !url.endsWith("/ready"),
        json: async () => ({ status: "ok", service: "stockpilot-api" }),
      })),
    );
    render(<App />);
    expect(await screen.findByText("API connectée")).toBeInTheDocument();
    expect(
      await screen.findByText("Connexion PostgreSQL non confirmée."),
    ).toBeInTheDocument();
    expect(screen.getByText("Indisponible")).toBeInTheDocument();
  });

  it("signale une panne réseau sans afficher une disponibilité fictive", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Network error")),
    );
    render(<App />);
    expect(await screen.findByText("API déconnectée")).toBeInTheDocument();
    expect(screen.getAllByText("Indisponible")).toHaveLength(2);
  });

  it("affiche les modules futurs comme non implémentés", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Network error")),
    );
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: /Stocks/ }));
    expect(
      await screen.findByText(/Ce module n’est pas encore implémenté/),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Revenir au tableau de bord" }),
    );
    expect(
      screen.getByRole("heading", { name: "Tableau de bord", level: 1 }),
    ).toBeInTheDocument();
  });
});
