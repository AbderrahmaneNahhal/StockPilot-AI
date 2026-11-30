import { useEffect, useState } from "react";
import { AppLayout } from "./layouts/AppLayout";
import { Dashboard } from "./pages/Dashboard";
import { ComingSoon } from "./pages/ComingSoon";
import { navigation } from "./features/navigation";
import type { NavigationItem } from "./features/navigation";
import { useSystemStatus } from "./hooks/useSystemStatus";

function getCurrentPage() {
  return (
    navigation.find((item) => item.id === window.location.hash.slice(1)) ||
    navigation[0]
  );
}

export default function App() {
  const [current, setCurrent] = useState(getCurrentPage);
  const { status, refreshing, refresh } = useSystemStatus();
  useEffect(() => {
    const onHashChange = () => setCurrent(getCurrentPage());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  useEffect(() => {
    document.title = `StockPilot AI · ${current.label}`;
  }, [current]);
  const navigate = (item: NavigationItem) => {
    window.location.hash = item.id;
    setCurrent(item);
  };
  return (
    <AppLayout current={current} onNavigate={navigate} apiState={status.api}>
      {current.id === "dashboard" ? (
        <Dashboard
          status={status}
          refreshing={refreshing}
          onRefresh={() => void refresh()}
          onNavigate={navigate}
        />
      ) : (
        <ComingSoon item={current} onBack={() => navigate(navigation[0])} />
      )}
    </AppLayout>
  );
}
