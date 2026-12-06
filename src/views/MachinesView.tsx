import { MonitorCog } from "lucide-react";

import { MetricMeter } from "../components/MetricMeter";
import { SystemInfo, SystemInfoRow } from "../components/SystemInfo";
import { Badge, Card, Empty } from "../components/ui";
import type { AgentMetrics, MachineStatus } from "../lib/api";
import { formatBytes, formatUptime, usagePercent } from "../lib/format";

function machineKernel(metrics: AgentMetrics): string {
  return [metrics.system.kernel, metrics.system.architecture]
    .filter(Boolean)
    .join(" · ");
}

function MachineSystem({ metrics }: { metrics: AgentMetrics }) {
  const kernel = machineKernel(metrics);

  return (
    <SystemInfo>
      <SystemInfoRow label="Système" value={metrics.system.os} />
      <SystemInfoRow label="Machine" value={metrics.system.model} />
      {kernel && <SystemInfoRow label="Noyau" value={kernel} />}
      {metrics.system.uptime_seconds > 0 && (
        <SystemInfoRow
          label="Uptime"
          value={formatUptime(metrics.system.uptime_seconds)}
        />
      )}
    </SystemInfo>
  );
}

function MachineCpu({ metrics }: { metrics: AgentMetrics }) {
  const { cpu } = metrics;

  if (!cpu.model && cpu.logical_cores <= 0) {
    return null;
  }

  const physicalCores =
    cpu.physical_cores === null ? "" : `${cpu.physical_cores} cœurs / `;
  const coreCount =
    cpu.logical_cores > 0
      ? ` · ${physicalCores}${cpu.logical_cores} threads`
      : "";
  const temperature =
    cpu.temperature_c === null ? "" : ` · ${cpu.temperature_c.toFixed(1)} °C`;

  return (
    <section>
      <h3 className="mb-2 text-sm font-medium">CPU</h3>
      <p className="mb-3 text-xs text-muted-foreground">
        {cpu.model || "Modèle inconnu"}
        {coreCount}
        {temperature}
      </p>

      {cpu.usage_percent !== null ? (
        <MetricMeter
          label="Utilisation"
          value={cpu.usage_percent}
          detail={`${cpu.usage_percent.toFixed(1)} %`}
        />
      ) : (
        <p className="text-xs text-muted-foreground">
          Charge 1 min : {cpu.load_1m.toFixed(2)}
        </p>
      )}
    </section>
  );
}

function MachineMemory({ metrics }: { metrics: AgentMetrics }) {
  return (
    <>
      {metrics.memory.total_bytes > 0 && (
        <MetricMeter
          label="Mémoire"
          value={
            metrics.memory.usage_percent ??
            usagePercent(metrics.memory.used_bytes, metrics.memory.total_bytes)
          }
          detail={`${formatBytes(metrics.memory.used_bytes)} / ${formatBytes(metrics.memory.total_bytes)}`}
        />
      )}

      {metrics.swap.total_bytes > 0 && (
        <MetricMeter
          label="Swap"
          value={
            metrics.swap.usage_percent ??
            usagePercent(metrics.swap.used_bytes, metrics.swap.total_bytes)
          }
          detail={`${formatBytes(metrics.swap.used_bytes)} / ${formatBytes(metrics.swap.total_bytes)}`}
        />
      )}
    </>
  );
}

function MachineGpus({ metrics }: { metrics: AgentMetrics }) {
  const visibleGpus = metrics.gpus.filter(
    (gpu) => gpu.utilization_percent !== null || gpu.memory_total_bytes > 0,
  );

  if (visibleGpus.length === 0) {
    return null;
  }

  return (
    <section>
      <h3 className="mb-3 text-sm font-medium">GPU</h3>
      <div className="space-y-4">
        {visibleGpus.map((gpu, index) => (
          <div key={gpu.id || `${gpu.name}-${index}`} className="space-y-2">
            {gpu.utilization_percent !== null && (
              <MetricMeter
                label={`GPU ${index + 1} · utilisation`}
                value={gpu.utilization_percent}
                detail={`${gpu.utilization_percent.toFixed(1)} %`}
              />
            )}

            {gpu.memory_total_bytes > 0 && (
              <MetricMeter
                label={`GPU ${index + 1} · mémoire`}
                value={usagePercent(
                  gpu.memory_used_bytes,
                  gpu.memory_total_bytes,
                )}
                detail={`${formatBytes(gpu.memory_used_bytes)} / ${formatBytes(gpu.memory_total_bytes)}`}
              />
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

function MachinePower({ metrics }: { metrics: AgentMetrics }) {
  if (!metrics.power) {
    return null;
  }

  return (
    <section>
      <h3 className="mb-3 text-sm font-medium">Alimentation</h3>
      <p className="mb-3 text-xs text-muted-foreground">
        {metrics.power.ac_connected ? "Secteur connecté" : "Sur batterie"}
      </p>
      <div className="space-y-4">
        {metrics.power.batteries.map((battery) => (
          <div key={battery.id || battery.model}>
            {battery.capacity_percent === null ? (
              <p className="text-xs text-muted-foreground">
                {battery.model} · {battery.status || "État inconnu"}
              </p>
            ) : (
              <MetricMeter
                label={battery.model}
                value={battery.capacity_percent}
                detail={`${battery.capacity_percent.toFixed(0)} % · ${battery.status}`}
              />
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

function MachineFilesystems({ metrics }: { metrics: AgentMetrics }) {
  if (metrics.filesystems.length === 0) {
    return null;
  }

  return (
    <section>
      <h3 className="mb-3 text-sm font-medium">Disques</h3>
      <div className="space-y-4">
        {metrics.filesystems.map((filesystem) => (
          <MetricMeter
            key={`${filesystem.device}-${filesystem.mountpoint}`}
            label={`${filesystem.mountpoint}${
              filesystem.filesystem ? ` · ${filesystem.filesystem}` : ""
            }`}
            value={
              filesystem.usage_percent ??
              usagePercent(filesystem.used_bytes, filesystem.total_bytes)
            }
            detail={`${formatBytes(filesystem.used_bytes)} / ${formatBytes(filesystem.total_bytes)}`}
          />
        ))}
      </div>
    </section>
  );
}

function MachineMetrics({ metrics }: { metrics: AgentMetrics }) {
  return (
    <div className="space-y-5 p-5">
      <MachineSystem metrics={metrics} />
      <MachineCpu metrics={metrics} />
      <MachineMemory metrics={metrics} />
      <MachineGpus metrics={metrics} />
      <MachineFilesystems metrics={metrics} />
      <MachinePower metrics={metrics} />
    </div>
  );
}

function NasCard({ nas }: { nas: MachineStatus }) {
  const filesystem = nas.metrics?.filesystems[0];

  return (
    <div className="mx-4 mb-4 rounded-xl border border-brand/30 bg-brand/5 p-4">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold">Stockage NAS</p>
          <p className="font-mono text-xs text-muted-foreground">
            {filesystem?.mountpoint || nas.address}
          </p>
        </div>
        <Badge status={nas.status === "online" ? "healthy" : "down"} />
      </div>

      {filesystem ? (
        <MetricMeter
          label={filesystem.filesystem || "Stockage"}
          value={
            filesystem.usage_percent ??
            usagePercent(filesystem.used_bytes, filesystem.total_bytes)
          }
          detail={`${formatBytes(filesystem.used_bytes)} / ${formatBytes(filesystem.total_bytes)}`}
        />
      ) : (
        <p className="text-xs text-muted-foreground">
          Métriques indisponibles{nas.error ? ` · ${nas.error}` : ""}
        </p>
      )}
    </div>
  );
}

interface MachineCardProps {
  machine: MachineStatus;
  nas?: MachineStatus;
}

function MachineCard({ machine, nas }: MachineCardProps) {
  return (
    <Card className="overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-border p-5">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand text-brand-foreground">
            <MonitorCog className="size-5" />
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold">{machine.name}</h2>
            <p className="truncate font-mono text-xs text-muted-foreground">
              {machine.address}
            </p>
          </div>
        </div>
        <Badge status={machine.status === "online" ? "healthy" : "down"} />
      </div>

      {machine.metrics ? (
        <MachineMetrics metrics={machine.metrics} />
      ) : (
        <div className="p-5">
          <Empty>
            Métriques indisponibles
            {machine.error ? ` · ${machine.error}` : ""}
          </Empty>
        </div>
      )}

      {nas && <NasCard nas={nas} />}
    </Card>
  );
}

export function MachinesView({ machines }: { machines: MachineStatus[] }) {
  if (machines.length === 0) {
    return <Empty>Aucune machine n’est configurée.</Empty>;
  }

  // stockage monté rattaché à l'hôte local ; ordre des cartes = ordre de machines.local.toml
  const nas = machines.find((machine) => machine.source === "mount");
  const hosts = machines.filter((machine) => machine.source !== "mount");

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2 xl:grid-cols-4">
      {hosts.map((machine) => (
        <MachineCard
          key={machine.id}
          machine={machine}
          nas={machine.source === "local" ? nas : undefined}
        />
      ))}
    </div>
  );
}
