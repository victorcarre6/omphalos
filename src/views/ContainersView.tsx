import { Box, ChevronDown, ScrollText } from "lucide-react";

import { Badge, Card, Empty } from "../components/ui";
import { useContainers } from "../hooks/useContainers";
import type { ContainerInfo } from "../lib/containers";
import { formatBytes, formatUptime } from "../lib/format";

function containerBadge(container: ContainerInfo) {
  if (container.state !== "running") {
    return <Badge status="down" />;
  }
  if (container.health === "unhealthy") {
    return <Badge status="degraded" />;
  }
  return <Badge status="healthy" />;
}

function ContainerFacts({ container }: { container: ContainerInfo }) {
  const facts = [
    container.uptime_seconds === null
      ? container.status
      : `Uptime ${formatUptime(container.uptime_seconds)}`,
    `${container.restart_count} redémarrage${container.restart_count === 1 ? "" : "s"}`,
    container.restart_policy && `Politique ${container.restart_policy}`,
    container.cpu_limit > 0 && `${container.cpu_limit} CPU`,
    container.memory_limit > 0 && `${formatBytes(container.memory_limit)} max`,
  ].filter(Boolean);

  return (
    <div className="flex flex-wrap gap-2">
      {facts.map((fact) => (
        <span
          key={String(fact)}
          className="rounded-full border border-border bg-secondary px-2.5 py-1 text-xs text-secondary-foreground"
        >
          {fact}
        </span>
      ))}
    </div>
  );
}

function ContainerMetadata({ container }: { container: ContainerInfo }) {
  return (
    <div className="grid gap-3 text-xs sm:grid-cols-2">
      <div>
        <p className="mb-1 text-muted-foreground">Ports</p>
        <p className="break-words font-mono">
          {container.ports.join(", ") || "Aucun port publié"}
        </p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">Réseaux</p>
        <p className="break-words font-mono">
          {container.networks.join(", ") || "Aucun"}
        </p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">Volumes</p>
        <p className="break-words font-mono">
          {container.mounts.length > 0
            ? container.mounts
                .map(
                  (mount) =>
                    `${mount.destination}${mount.read_only ? " (ro)" : ""}`,
                )
                .join(", ")
            : "Aucun"}
        </p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">ID</p>
        <p className="font-mono">{container.id}</p>
      </div>
    </div>
  );
}

function ContainerLogs({ container }: { container: ContainerInfo }) {
  return (
    <details className="group rounded-xl border border-border bg-muted/50">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2 text-sm font-medium">
        <span className="flex items-center gap-2">
          <ScrollText className="size-4" />
          Dernières lignes de logs
        </span>
        <ChevronDown className="size-4 transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t border-border p-3">
        {container.logs ? (
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all font-mono text-[11px] leading-5 text-muted-foreground">
            {container.logs}
          </pre>
        ) : (
          <p className="text-xs text-muted-foreground">
            {container.log_error || "Aucun log récent."}
          </p>
        )}
      </div>
    </details>
  );
}

function ContainerCard({ container }: { container: ContainerInfo }) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand text-brand-foreground">
            <Box className="size-5" />
          </div>
          <div className="min-w-0">
            <h2 className="truncate font-semibold">{container.name}</h2>
            <p className="truncate text-xs text-muted-foreground">
              {container.image}
            </p>
          </div>
        </div>
        {containerBadge(container)}
      </div>

      <div className="mt-4 space-y-4">
        <ContainerFacts container={container} />

        {(container.oom_killed || container.exit_code) && (
          <p className="rounded-lg bg-error/10 px-3 py-2 text-xs text-error">
            {container.oom_killed
              ? "Arrêt causé par un dépassement mémoire"
              : `Dernier code de sortie : ${container.exit_code}`}
          </p>
        )}

        <ContainerMetadata container={container} />
        <ContainerLogs container={container} />
      </div>
    </Card>
  );
}

export function ContainersView() {
  const { data, error } = useContainers();

  return (
    <div>
      {error && !data?.containers.length ? (
        <Empty>{error}</Empty>
      ) : !data ? (
        <div className="py-16 text-center text-sm text-muted-foreground">
          Chargement des conteneurs…
        </div>
      ) : data.containers.length === 0 ? (
        <Empty>Aucun conteneur trouvé.</Empty>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          {data.containers.map((container) => (
            <ContainerCard key={container.id} container={container} />
          ))}
        </div>
      )}
    </div>
  );
}
