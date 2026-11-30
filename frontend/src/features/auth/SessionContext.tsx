import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { User } from "../../types/catalog";
import { listenSession, restoreSession } from "../../services/client";

interface SessionState {
  user: User | null;
  loading: boolean;
  error: string;
  retry: () => void;
}
const Context = createContext<SessionState | undefined>(undefined);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => listenSession(setUser), []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    void restoreSession()
      .then((result) => {
        if (active) setUser(result);
      })
      .catch(() => {
        if (active)
          setError(
            "Impossible de vérifier votre session. Vérifiez la connexion puis réessayez.",
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [attempt]);
  return (
    <Context.Provider
      value={{
        user,
        loading,
        error,
        retry: () => setAttempt((value) => value + 1),
      }}
    >
      {children}
    </Context.Provider>
  );
}
export function useSession() {
  const context = useContext(Context);
  if (!context) throw new Error("SessionProvider absent");
  return context;
}
