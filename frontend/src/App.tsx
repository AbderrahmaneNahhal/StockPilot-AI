import { useEffect, useState } from "react";
import { AppLayout } from "./layouts/AppLayout";
import { Dashboard } from "./pages/Dashboard";
import { ComingSoon } from "./pages/ComingSoon";
import { navigation } from "./features/navigation";
import type { NavigationItem } from "./features/navigation";
import { useSystemStatus } from "./hooks/useSystemStatus";
import { Products } from "./pages/Products";
import { Taxonomies } from "./pages/Taxonomies";
import { Users } from "./pages/Users";
import { Profile } from "./pages/Profile";
import { Login } from "./pages/Login";
import { Contacts } from "./pages/Contacts";
import { ImportExport } from "./pages/ImportExport";
import { Stocks } from "./pages/Stocks";
import { Documents } from "./pages/Documents";
import { RecipeAssistant } from "./pages/RecipeAssistant";
import { Loading } from "./components/feedback";
import { visibleNavigation } from "./features/navigation";
import { SessionProvider, useSession } from "./features/auth/SessionContext";

function getCurrentPage() {
  const route = window.location.hash.slice(1);
  return (
    navigation.find((item) => item.id === (route.startsWith("documents/") ? "documents" : route)) ||
    navigation[0]
  );
}

export function Workspace() {
  const { user, loading, error, retry } = useSession();
  const [current, setCurrent] = useState(getCurrentPage);
  const { status, refreshing, refresh, documents } = useSystemStatus();
  useEffect(() => {
    const onHashChange = () => setCurrent(getCurrentPage());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  useEffect(() => {
    document.title = `StockPilot AI · ${user ? current.label : "Connexion"}`;
  }, [current, user]);
  const navigate = (item: NavigationItem) => {
    window.location.hash = item.id;
    setCurrent(item);
  };
  if (loading) return <Loading />;
  if (error)
    return (
      <div className="session-error">
        <h1>Connexion à vérifier</h1>
        <p role="alert">{error}</p>
        <button className="primary-button" onClick={retry}>
          Réessayer
        </button>
      </div>
    );
  if (!user) return <Login />;
  const documentsVisible = Boolean(documents && documents !== "disabled");
  const allowed = visibleNavigation(user.role).some(
    (item) => item.id === current.id && (item.id !== "documents" || documentsVisible),
  );
  let content;
  if (user.role === "CUSTOMER" && current.id === "dashboard")
    content = <Profile />;
  else if (current.id === "documents" && documents === undefined) content = <Loading />;
  else if (!allowed)
    content = (
      <div className="empty-state">
        <h1>Accès non autorisé</h1>
        <p>Votre rôle ne permet pas de consulter cette page.</p>
        <button
          className="primary-button"
          onClick={() =>
            navigate(navigation.find((item) => item.id === "profile")!)
          }
        >
          Ouvrir mon profil
        </button>
      </div>
    );
  else if (current.id === "dashboard")
    content = (
      <Dashboard
        status={status}
        refreshing={refreshing}
        onRefresh={() => void refresh()}
        onNavigate={navigate}
      />
    );
  else if (current.id === "products") content = <Products />;
  else if (current.id === "customers" || current.id === "suppliers")
    content = <Contacts key={current.id} kind={current.id} />;
  else if (current.id === "transfers") content = <ImportExport />;
  else if (current.id === "documents") content = <Documents admissionOpen={documents === "ready"} />;
  else if (current.id === "assistant" && import.meta.env.VITE_RAG_RECIPE === "true") content = <RecipeAssistant />;
  else if (
    [
      "stocks",
      "stock-locations",
      "movements",
      "stock-transfers",
      "reservations",
      "inventories",
      "vehicle-stock",
    ].includes(current.id)
  )
    content = <Stocks key={current.id} view={current.id} />;
  else if (current.id === "categories" || current.id === "brands")
    content = <Taxonomies key={current.id} kind={current.id} />;
  else if (current.id === "users") content = <Users />;
  else if (current.id === "profile") content = <Profile />;
  else
    content = (
      <ComingSoon item={current} onBack={() => navigate(navigation[0])} />
    );
  return (
    <AppLayout current={current} onNavigate={navigate} apiState={status.api} documentsVisible={documentsVisible}>
      {content}
    </AppLayout>
  );
}
export default function App() {
  return (
    <SessionProvider>
      <Workspace />
    </SessionProvider>
  );
}
