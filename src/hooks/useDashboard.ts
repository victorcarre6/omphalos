import { useCallback, useEffect, useRef, useState } from "react";

import { fetchDashboard, refreshDashboard, type DashboardData } from "../lib/api";

const REFRESH_INTERVAL_MS = 30_000;

export function useDashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  const refresh = useCallback(async (force = false) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setLoading(true);

    try {
      const snapshot = force
        ? await refreshDashboard()
        : await fetchDashboard(AbortSignal.timeout(5_000));
      if (snapshot === null) {
        setError("Premier relevé Omphalos en attente.");
        return;
      }
      setData(snapshot);
      setError(null);
    } catch (error) {
      const timedOut = error instanceof DOMException && error.name === "TimeoutError";
      const message = force && timedOut
        ? "Aucun nouveau relevé reçu dans le délai d’actualisation."
        : "Impossible de joindre le serveur Omphalos.";
      setError(message);
    } finally {
      inFlight.current = false;
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const hasData = data !== null;
  useEffect(() => {
    const timer = window.setInterval(() => {
      void refresh();
    }, hasData ? REFRESH_INTERVAL_MS : 2_000);

    return () => window.clearInterval(timer);
  }, [hasData, refresh]);

  return { data, loading, error, refresh };
}
