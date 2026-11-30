import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Login } from "../../pages/Login";
import { SessionProvider, useSession } from "./SessionContext";
import { api, login, logout } from "../../services/client";

const user = {
  id: "test-user",
  username: "fictif",
  display_name: "Utilisateur fictif",
  role: "ADMIN",
  is_active: true,
  created_at: "2026-01-01",
  updated_at: "2026-01-01",
};
const token = {
  access_token: "test-access-token",
  csrf_token: "test-csrf",
  expires_in: 600,
  user,
};
function ProfileProbe() {
  const session = useSession();
  return (
    <div>
      {session.loading
        ? "Chargement session"
        : session.user?.display_name || "Anonyme"}
      {session.error && <p>{session.error}</p>}
    </div>
  );
}
afterEach(() => {
  document.cookie = "sp_csrf=; max-age=0; path=/";
});

describe("Authentification frontend", () => {
  it("envoie le username email et le mot de passe exact dans un objet JSON", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(token)));
    vi.stubGlobal("fetch", fetchMock);
    const password = " Secret de test fictif-é!$ ";
    render(<Login />);
    fireEvent.change(screen.getByLabelText("Identifiant"), {
      target: { value: "admin@stockpilot.local" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: password },
    });
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, options] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/auth\/login$/);
    expect(options.method).toBe("POST");
    expect(new Headers(options.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(options.body as string)).toEqual({
      username: "admin@stockpilot.local",
      password,
    });
  });
  it("présente un formulaire et affiche une erreur de connexion compréhensible", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Identifiants invalides." }), {
          status: 401,
        }),
      ),
    );
    render(<Login />);
    fireEvent.change(screen.getByLabelText("Identifiant"), {
      target: { value: "fictif" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "invalid-test" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Identifiants invalides.",
    );
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  });
  it("reste anonyme sans cookie et ne restaure aucun jeton depuis localStorage", async () => {
    const storage = vi.spyOn(Storage.prototype, "getItem");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(
      <SessionProvider>
        <ProfileProbe />
      </SessionProvider>,
    );
    expect(await screen.findByText("Anonyme")).toBeInTheDocument();
    expect(storage).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("restaure la session avec le double jeton CSRF et ne persiste pas le JWT", async () => {
    document.cookie = "sp_csrf=test-csrf; path=/";
    const storage = vi.spyOn(Storage.prototype, "setItem");
    const fetchMock = vi
      .fn()
      .mockImplementation(
        async () => new Response(JSON.stringify(token), { status: 200 }),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(
      <SessionProvider>
        <ProfileProbe />
      </SessionProvider>,
    );
    expect(await screen.findByText("Utilisateur fictif")).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toMatch(/auth\/refresh$/);
    expect(fetchMock.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe(
      "test-csrf",
    );
    expect(storage).not.toHaveBeenCalled();
  });
  it("révoque côté serveur avant de fermer la session locale", async () => {
    document.cookie = "sp_csrf=test-csrf; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/logout")
          ? new Response(null, { status: 204 })
          : new Response(JSON.stringify(token), { status: 200 }),
      ),
    );
    render(
      <SessionProvider>
        <ProfileProbe />
      </SessionProvider>,
    );
    expect(await screen.findByText("Utilisateur fictif")).toBeInTheDocument();
    await logout();
    expect(await screen.findByText("Anonyme")).toBeInTheDocument();
  });
  it("renouvelle une seule session pour deux requêtes expirées concurrentes", async () => {
    document.cookie = "sp_csrf=test-csrf; path=/";
    let refreshed = false;
    let refreshCount = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/login")) return new Response(JSON.stringify(token));
        if (url.endsWith("/refresh")) {
          refreshCount++;
          await Promise.resolve();
          refreshed = true;
          return new Response(
            JSON.stringify({ ...token, access_token: "renewed" }),
          );
        }
        return refreshed
          ? new Response(JSON.stringify({ items: [] }))
          : new Response(JSON.stringify({ detail: "Expired" }), {
              status: 401,
            });
      }),
    );
    await login("fictif", "test-password-only");
    const [a, b] = await Promise.all([api("/products"), api("/products")]);
    expect(a).toEqual({ items: [] });
    expect(b).toEqual({ items: [] });
    expect(refreshCount).toBe(1);
  });
  it("n’affiche pas de session connectée lorsque le renouvellement est refusé", async () => {
    document.cookie = "sp_csrf=test-csrf; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: "Session expirée" }), {
            status: 401,
          }),
      ),
    );
    render(
      <SessionProvider>
        <ProfileProbe />
      </SessionProvider>,
    );
    await waitFor(() =>
      expect(screen.getByText("Anonyme")).toBeInTheDocument(),
    );
  });
});
