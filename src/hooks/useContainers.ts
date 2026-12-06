import { useCallback, useEffect, useRef, useState } from "react";

import { fetchContainers, type ContainersData } from "../lib/containers";

const REFRESH_INTERVAL_MS = 15_000;

export function useContainers() {
  const [data, setData] = useState<ContainersData | null>(null);
  const [loading, setLoading] = useState(true);
  const [requestError, setRequestError] = useState<string | null>(null);
  const mounted = useRef(true);

  const refresh = useCallback(async (force = false) => {
    setLoading(true);
    try {
      const result = await fetchContainers(force);
      if (mounted.current) {
        setData(result);
        setRequestError(null);
      }
    } catch {
      if (mounted.current) {
        setRequestError("Impossible de récupérer les informations Docker.");
      }
    } finally {
      if (mounted.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    void refresh();

    const timer = window.setInterval(() => void refresh(), REFRESH_INTERVAL_MS);
    return () => {
      mounted.current = false;
      window.clearInterval(timer);
    };
  }, [refresh]);

  return { data, loading, error: requestError ?? data?.error ?? null, refresh };
}
