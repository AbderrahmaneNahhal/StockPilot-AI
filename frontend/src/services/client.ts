import { apiBaseUrl } from "./api";
import type { User } from "../types/catalog";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
interface TokenResponse {
  access_token: string;
  csrf_token: string;
  expires_in: number;
  user: User;
}
let accessToken: string | null = null;
let refreshPromise: Promise<User | null> | null = null;
let listener: ((user: User | null) => void) | null = null;
export function listenSession(callback: (user: User | null) => void) {
  listener = callback;
  return () => {
    if (listener === callback) listener = null;
  };
}
function csrfToken() {
  return (
    document.cookie
      .split("; ")
      .find((item) => item.startsWith("sp_csrf="))
      ?.split("=")
      .slice(1)
      .join("=") || ""
  );
}

async function parseError(response: Response) {
  let message =
    response.status === 413
      ? "Le fichier est trop volumineux."
      : "La requête a échoué.";
  try {
    const data = await response.json();
    if (typeof data.detail === "string") message = data.detail;
    else if (Array.isArray(data.detail))
      message = data.detail
        .map(
          (item: { loc?: string[]; msg: string }) =>
            `${item.loc?.slice(1).join(".") || "Champ"} : ${item.msg}`,
        )
        .join(" · ");
  } catch {
    /* Réponse proxy non JSON */
  }
  return new ApiError(response.status, message);
}

export async function request(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<Response> {
  const headers = new Headers(options.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (typeof options.body === "string")
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      headers,
      credentials: "include",
      cache: "no-store",
      signal: options.signal || AbortSignal.timeout(15000),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(0, "Connexion au serveur impossible. Réessayez.");
  }
  if (
    response.status === 401 &&
    retry &&
    !["/auth/login", "/auth/refresh", "/auth/logout"].includes(path)
  ) {
    const user = await restoreSession();
    if (user) return request(path, options, false);
  }
  if (!response.ok) throw await parseError(response);
  return response;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await request(path, options);
  return response.status === 204
    ? (undefined as T)
    : ((await response.json()) as T);
}

function acceptToken(data: TokenResponse) {
  accessToken = data.access_token;
  listener?.(data.user);
  return data.user;
}
export async function login(username: string, password: string): Promise<User> {
  const response = await request(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ username, password }) },
    false,
  );
  return acceptToken(await response.json());
}
export async function restoreSession(): Promise<User | null> {
  if (refreshPromise) return refreshPromise;
  const csrf = csrfToken();
  if (!csrf) {
    accessToken = null;
    listener?.(null);
    return null;
  }
  refreshPromise = (async () => {
    try {
      const response = await request(
        "/auth/refresh",
        { method: "POST", headers: { "X-CSRF-Token": csrf } },
        false,
      );
      return acceptToken(await response.json());
    } catch (error) {
      if (
        error instanceof ApiError &&
        (error.status === 401 || error.status === 403)
      ) {
        accessToken = null;
        listener?.(null);
        return null;
      }
      throw error;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}
export async function logout() {
  await request(
    "/auth/logout",
    { method: "POST", headers: { "X-CSRF-Token": csrfToken() } },
    false,
  );
  accessToken = null;
  listener?.(null);
}
