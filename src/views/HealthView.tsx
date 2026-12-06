import { HardDrive, MonitorCog, Server } from "lucide-react";

import { MetricMeter } from "../components/MetricMeter";
import { ServiceIcon } from "../components/ServiceCard";
import { SystemInfo, SystemInfoRow } from "../components/SystemInfo";
import { Badge, Card, Empty } from "../components/ui";
import type {
  Check,
  DashboardData,
  Host,
  MachineStatus,
  Service,
} from "../lib/api";
import { formatBytes, formatUptime, usagePercent } from "../lib/format";

interface ServiceHealthRowProps {
  service: Service;
  check?: Check;
}

function ServiceHealthRow({ service, check }: ServiceHealthRowProps) {
  const detail = check?.error ??
    `${check?.status_code ?? "—"} · ${check?.latency_ms ?? "—"} ms`;

  return (
    <div className="flex items-center gap-3 py-3">
      <ServiceIcon service={service} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{service.name}</p>
        <p className="truncate text-xs text-muted-foreground">{detail}</p>
      </div>
      <Badge status={check?.status ?? "unknown"} />
    </div>
  );
}

function ServiceHealth({ data }: { data: DashboardData }) {
  const checks = new Map(data.checks.map((check) => [check.id, check]));

  return (
    <Card className="p-5">
      <h2 className="text-base font-semibold">Disponibilité des services</h2>

      {data.services.length > 0 ? (
        <div className="mt-4 divide-y divide-border">
          {data.services.map((service) => (
            <ServiceHealthRow
              key={service.id}
              service={service}
              check={checks.get(service.id)}
            />
          ))}
        </div>
      ) : (
        <div className="mt-4">
          <Empty>Aucun service n’est configuré.</Empty>
        </div>
      )}
    </Card>
  );
}

function InfrastructureHealth({ machines }: { machines: MachineStatus[] }) {
  const online = machines.filter((machine) => machine.status === "online").length;

  return (
    <Card className="p-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Infrastructure</h2>
          <p className="text-xs text-muted-foreground">
            {online} / {machines.length} éléments en ligne
          </p>
        </div>
        <MonitorCog className="size-5 text-brand" />
      </div>

      <div className="mt-4 divide-y divide-border">
        {machines.map((machine) => (
          <div key={machine.id} className="flex items-center gap-3 py-3">
            {machine.source === "mount" ? (
              <HardDrive className="size-4 shrink-0 text-brand" />
            ) : (
              <Server className="size-4 shrink-0 text-brand" />
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{machine.name}</p>
              <p className="truncate font-mono text-xs text-muted-foreground">
                {machine.error || machine.address}
              </p>
            </div>
            <Badge status={machine.status === "online" ? "healthy" : "down"} />
          </div>
        ))}
      </div>
    </Card>
  );
}

function LoadAverages({ host }: { host: Host }) {
  const averages = [
    { label: "1 min", value: host.load_1m },
    { label: "5 min", value: host.load_5m },
    { label: "15 min", value: host.load_15m },
  ];

  return (
    <div>
      <p className="mb-3 text-sm">Charge système</p>
      <div className="grid grid-cols-3 gap-2">
        {averages.map((average) => (
          <div key={average.label} className="rounded-lg border border-border bg-muted p-3 text-center">
            <p className="text-lg font-semibold tabular-nums">
              {average.value.toFixed(2)}
            </p>
            <p className="text-[11px] text-muted-foreground">{average.label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function HostHealth({ host }: { host: Host }) {
  const memoryUsage = usagePercent(host.memory_used, host.memory_total);
  const swapUsage = usagePercent(host.swap_used, host.swap_total);
  const cpu = `${host.cpu_model || "—"} (${host.cpu_count})${
    host.cpu_temperature === null
      ? ""
      : ` · ${host.cpu_temperature.toFixed(1)} °C`
  }`;

  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold">{host.hostname}</h2>
          <p className="text-xs text-muted-foreground">
            En ligne depuis {formatUptime(host.uptime_seconds)}
          </p>
        </div>
        <Server className="size-5 text-brand" />
      </div>

      <div className="mt-5 space-y-5">
        <SystemInfo>
          <SystemInfoRow label="OS" value={host.os} />
          <SystemInfoRow label="Machine" value={host.model} />
          <SystemInfoRow label="Noyau" value={host.kernel} />
          <SystemInfoRow label="CPU" value={cpu} />
        </SystemInfo>

        <MetricMeter
          label="Mémoire"
          value={memoryUsage}
          detail={`${formatBytes(host.memory_used)} / ${formatBytes(host.memory_total)}`}
        />

        {host.swap_total > 0 && (
          <MetricMeter
            label="Swap"
            value={swapUsage}
            detail={`${formatBytes(host.swap_used)} / ${formatBytes(host.swap_total)}`}
          />
        )}

        <div className="space-y-4">
          {host.filesystems.map((filesystem) => (
            <MetricMeter
              key={filesystem.mount}
              label={`Disque (${filesystem.mount})${
                filesystem.filesystem ? ` · ${filesystem.filesystem}` : ""
              }`}
              value={usagePercent(filesystem.used, filesystem.total)}
              detail={`${formatBytes(filesystem.used)} / ${formatBytes(filesystem.total)}`}
            />
          ))}
        </div>

        {host.power && (
          <div>
            <div className="mb-2 flex items-center justify-between gap-3 text-sm">
              <span>Batterie ({host.power.model})</span>
              <span className="text-right text-muted-foreground">
                {host.power.ac_connected ? "Secteur connecté" : host.power.status}
              </span>
            </div>
            {host.power.capacity !== null && (
              <MetricMeter
                label="Charge"
                value={host.power.capacity}
                detail={`${host.power.capacity} %`}
              />
            )}
          </div>
        )}

        <LoadAverages host={host} />
      </div>
    </Card>
  );
}

export function HealthView({ data }: { data: DashboardData }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
      <ServiceHealth data={data} />
      <div className="space-y-5">
        <InfrastructureHealth machines={data.machines} />
        <HostHealth host={data.host} />
      </div>
    </div>
  );
}
