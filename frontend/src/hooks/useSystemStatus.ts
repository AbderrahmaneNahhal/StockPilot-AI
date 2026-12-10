import { useCallback, useEffect, useRef, useState } from "react";
import { checkService, documentCapability } from "../services/api";
import type { SystemStatus } from "../types/system";

export function useSystemStatus() {
  const [status, setStatus] = useState<SystemStatus>({
    api: "checking",
    database: "checking",
    checkedAt: null,
  });
  const [refreshing, setRefreshing] = useState(false);
  const [documents, setDocuments] = useState<string>();
  const activeController = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    activeController.current?.abort();
    const controller = new AbortController();
    activeController.current = controller;
    setRefreshing(true);
    const timeout = window.setTimeout(() => controller.abort(), 6000);
    try {
      const [api, database] = await Promise.allSettled([
        checkService("health", controller.signal),
        checkService("ready", controller.signal),
      ]);
      if (activeController.current === controller) {
        setStatus({
          api: api.status === "fulfilled" ? api.value : "down",
          database: database.status === "fulfilled" ? database.value : "down",
          checkedAt: new Date(),
        });
      }
      const capability = await documentCapability(controller.signal).catch(() => "disabled");
      if (activeController.current === controller) setDocuments(capability);
    } finally {
      window.clearTimeout(timeout);
      if (activeController.current === controller) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const interval = window.setInterval(() => void refresh(), 30000);
    return () => {
      window.clearInterval(interval);
      activeController.current?.abort();
      activeController.current = null;
    };
  }, [refresh]);

  return { status, refreshing, refresh, documents };
}
