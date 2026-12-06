import { Activity, Gauge, Wifi } from "lucide-react";
import type { ReactNode } from "react";

import { ServiceCard } from "../components/ServiceCard";
import { Card, Empty } from "../components/ui";
import type { Check, DashboardData } from "../lib/api";

type SummaryTone = "success" | "error" | "brand" | "neutral";

const summaryColors: Record<SummaryTone, string> = {
  success: "bg-success/10 text-success",
  error: "bg-error/10 text-error",
  brand: "bg-brand/10 text-brand",
  neutral: "bg-muted text-muted-foreground",
};

interface SummaryProps {
  icon: ReactNode;
  label: string;
  value: string;
  tone: SummaryTone;
}

function Summary({ icon, label, value, tone }: SummaryProps) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-3">
        <div className={`rounded-lg p-2 ${summaryColors[tone]}`}>{icon}</div>
        <div>
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="text-xl font-semibold tabular-nums">{value}</p>
        </div>
      </div>
    </Card>
  );
}

function mapChecks(checks: Check[]): Map<string, Check> {
  return new Map(checks.map((check) => [check.id, check]));
}

export function HomeView({ data }: { data: DashboardData }) {
  const checks = mapChecks(data.checks);
  const healthy = data.checks.filter(
    (check) => check.status === "healthy",
  ).length;
  const unavailable = data.checks.filter(
    (check) => check.status === "down",
  ).length;

  return (
    <div className="space-y-6">
      <section className="grid gap-3 sm:grid-cols-3">
        <Summary
          icon={<Wifi className="size-5" />}
          label="Services en ligne"
          value={`${healthy} / ${data.services.length}`}
          tone="success"
        />
        <Summary
          icon={<Activity className="size-5" />}
          label="Indisponibles"
          value={String(unavailable)}
          tone={unavailable > 0 ? "error" : "neutral"}
        />
        <Summary
          icon={<Gauge className="size-5" />}
          label="Charge système · 1 min"
          value={data.host.load_1m.toFixed(2)}
          tone="brand"
        />
      </section>

      <section>
        <h2 className="mb-3 text-sm font-semibold">Accès rapide</h2>

        {data.services.length > 0 ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {data.services.map((service) => (
              <ServiceCard
                key={service.id}
                service={service}
                check={checks.get(service.id)}
              />
            ))}
          </div>
        ) : (
          <Empty>Aucun service n’est configuré.</Empty>
        )}
      </section>
    </div>
  );
}
