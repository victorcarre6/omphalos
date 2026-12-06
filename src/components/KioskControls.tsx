import cn from "classnames";
import { Monitor } from "lucide-react";
import { useEffect, useState } from "react";

import {
  fetchKioskView,
  kioskViews,
  switchKioskView,
  type KioskView,
} from "../lib/kiosk";

const views: Record<KioskView, { label: string; description: string }> = {
  live: { label: "Live", description: "Flux Docker et probes HTTP en erreur" },
  resources: { label: "Ressources", description: "Ressources des machines dans btop" },
  logs: { label: "Logs NAS", description: "Journaux centralisés des projets" },
  health: { label: "Santé", description: "Anomalies Omphalos et activité Argos IA et Cyber" },
};

export function KioskControls() {
  const [activeView, setActiveView] = useState<KioskView | null>(null);
  const [pendingView, setPendingView] = useState<KioskView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchKioskView()
      .then((view) => {
        setActiveView(view);
        setError(null);
      })
      .catch(() => setError("Contrôleur TTY indisponible"));
  }, []);

  async function selectView(view: KioskView) {
    setPendingView(view);
    setError(null);

    try {
      const { active, error } = await switchKioskView(view);
      setActiveView(active);
      setError(error);
    } catch {
      const active = await fetchKioskView().catch(() => null);
      setActiveView(active);
      if (active !== view) setError("Bascule en attente de confirmation");
    } finally {
      setPendingView(null);
    }
  }

  return (
    <div
      aria-label="Vue de l'écran TTY"
      className="glass-group hidden items-center gap-1 p-1 md:flex"
      title={error ?? "Vue de l'écran TTY"}
    >
      <Monitor
        className={cn("mx-1 size-4", error && "text-error")}
        aria-hidden="true"
      />
      {error && <span role="status" className="max-w-28 px-1 text-xs text-error">{error}</span>}
      {kioskViews.map((view) => (
        <button
          key={view}
          type="button"
          disabled={pendingView !== null}
          aria-pressed={activeView === view}
          aria-description={views[view].description}
          title={views[view].description}
          onClick={() => void selectView(view)}
          className={cn(
            "segment h-7 px-2 text-xs font-medium disabled:opacity-50",
          )}
        >
          {views[view].label}
        </button>
      ))}
    </div>
  );
}
