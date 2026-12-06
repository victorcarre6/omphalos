import { Activity, Boxes, Home, MonitorCog, Plug } from "lucide-react";
import { useEffect, useState } from "react";

import { DashboardHeader } from "./components/DashboardHeader";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Tabs } from "./components/Tabs";
import { Empty } from "./components/ui";
import { useDashboard } from "./hooks/useDashboard";
import { HealthView } from "./views/HealthView";
import { HomeView } from "./views/HomeView";
import { MachinesView } from "./views/MachinesView";
import { ContainersView } from "./views/ContainersView";
import { McpsView } from "./views/McpsView";

type Tab = "home" | "containers" | "mcps" | "machines" | "health";

const tabs = [
  {
    value: "home" as const,
    label: "Accueil",
    icon: <Home className="size-4" />,
  },
  {
    value: "containers" as const,
    label: "Conteneurs",
    icon: <Boxes className="size-4" />,
  },
  {
    value: "mcps" as const,
    label: "Serveurs MCPs",
    icon: <Plug className="size-4" />,
  },
  {
    value: "machines" as const,
    label: "Machines",
    icon: <MonitorCog className="size-4" />,
  },
  {
    value: "health" as const,
    label: "Santé",
    icon: <Activity className="size-4" />,
  },
];

export function App() {
  const [tab, setTab] = useState<Tab>("home");
  const { data, loading, error, refresh } = useDashboard();
  const [now, setNow] = useState(Date.now);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const ageSeconds = data
    ? Math.max(0, Math.floor(now / 1000) - data.generated_at)
    : 0;

  return (
    <div className="min-h-screen text-foreground">
      <DashboardHeader
        loading={loading}
        onRefresh={() => void refresh(true)}
      />

      <main className="mx-auto w-full max-w-7xl px-6 py-6">
        <Tabs items={tabs} value={tab} onChange={setTab} />

        <div className="mt-5">
          {error && !data ? (
            <Empty>{error}</Empty>
          ) : !data ? (
            <div className="py-16 text-center text-sm text-muted-foreground">
              Chargement du réseau…
            </div>
          ) : (
            <ErrorBoundary key={tab}>
              {tab === "home" && <HomeView data={data} />}
              {tab === "containers" && <ContainersView />}
              {tab === "mcps" && <McpsView />}
              {tab === "machines" && <MachinesView machines={data.machines} />}
              {tab === "health" && <HealthView data={data} />}
            </ErrorBoundary>
          )}
        </div>

        {data && (
          <p className="mt-8 text-center text-xs text-muted-foreground">
            Dernière vérification à{" "}
            {new Date(data.generated_at * 1000).toLocaleTimeString("fr-FR", {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            })}
            {` · il y a ${ageSeconds} s`}
            {error ? ` · ${error}` : ""}
          </p>
        )}
      </main>
    </div>
  );
}
