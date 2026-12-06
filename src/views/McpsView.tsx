import { ChevronDown, Database, ExternalLink, Plug, Wrench } from "lucide-react";
import type { ReactNode } from "react";

import { Badge, Card, Empty } from "../components/ui";
import { useMcps } from "../hooks/useMcps";
import type {
  McpDependency,
  McpResource,
  McpServer,
  McpTool,
} from "../lib/mcps";

const transportLabels: Record<McpServer["transport"], string> = {
  http: "HTTP permanent",
  stdio: "stdio à la demande",
};

function factValue(value: string): string {
  return /^\d+$/.test(value)
    ? new Intl.NumberFormat("fr-FR").format(Number(value))
    : value;
}

function Pill({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-full border border-border bg-secondary px-2.5 py-1 text-xs text-secondary-foreground">
      {children}
    </span>
  );
}

function ServerFacts({ server }: { server: McpServer }) {
  const { check } = server;
  const facts = [
    server.host,
    transportLabels[server.transport],
    server.tools.length > 0 &&
      `${server.tools.length} outil${server.tools.length === 1 ? "" : "s"}`,
    server.resources.length > 0 &&
      `${server.resources.reduce((total, resource) => total + resource.count, 0)} ressources`,
    ...check.facts.map((fact) => `${fact.label} ${factValue(fact.value)}`),
    check.status !== "stopped" &&
      check.latency_ms > 0 &&
      `Sonde ${check.latency_ms} ms`,
  ].filter(Boolean);

  return (
    <div className="flex flex-wrap gap-2">
      {facts.map((fact) => (
        <Pill key={String(fact)}>{fact}</Pill>
      ))}
    </div>
  );
}

function DependencyChip({ dependency }: { dependency: McpDependency }) {
  const classes = dependency.ok
    ? "bg-success/15 text-success"
    : dependency.critical
      ? "bg-error/15 text-error"
      : "bg-warning/15 text-warning";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${classes}`}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {dependency.label}
      {!dependency.ok && !dependency.critical && " · facultatif"}
    </span>
  );
}

function ServerMetadata({ server }: { server: McpServer }) {
  return (
    <div className="grid gap-3 text-xs sm:grid-cols-2">
      <div>
        <p className="mb-1 text-muted-foreground">Point d'entrée</p>
        <p className="break-all font-mono">{server.url || "—"}</p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">Sonde</p>
        <p className="break-all font-mono">{server.health_url || "—"}</p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">Dépôt</p>
        <p className="break-all font-mono">{server.repository || "—"}</p>
      </div>
      <div>
        <p className="mb-1 text-muted-foreground">Interface</p>
        {server.service_url ? (
          <a
            className="inline-flex items-center gap-1.5 font-medium hover:underline"
            href={server.service_url}
          >
            {server.service_label}
            <ExternalLink className="size-3.5" />
          </a>
        ) : (
          <p className="text-muted-foreground">Aucune</p>
        )}
      </div>
    </div>
  );
}

function ToolEntry({ tool }: { tool: McpTool }) {
  return (
    <details className="group rounded-lg border border-border bg-muted/40">
      <summary className="flex cursor-pointer list-none items-center gap-2.5 px-3 py-2">
        <code className="shrink-0 font-mono text-xs font-semibold">
          {tool.name}
        </code>
        <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
          {tool.summary}
        </span>
        {tool.duration && (
          <span className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-[11px] text-secondary-foreground">
            {tool.duration}
          </span>
        )}
        <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
      </summary>

      <div className="space-y-3 border-t border-border p-3">
        <p className="text-xs leading-5">{tool.summary}</p>
        {tool.detail && (
          <p className="text-xs leading-5 text-muted-foreground">
            {tool.detail}
          </p>
        )}

        {tool.params.length > 0 ? (
          <dl className="space-y-2">
            {tool.params.map((param) => (
              <div key={param.name}>
                <dt className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                  <span className="font-semibold">{param.name}</span>
                  <span className="text-muted-foreground">{param.type}</span>
                  {param.required ? (
                    <span className="rounded bg-brand/15 px-1.5 font-sans text-[10px] font-semibold text-brand">
                      requis
                    </span>
                  ) : (
                    param.defaultValue && (
                      <span className="text-muted-foreground">
                        = {param.defaultValue}
                      </span>
                    )
                  )}
                </dt>
                <dd className="mt-0.5 text-[11px] leading-4 text-muted-foreground">
                  {param.description}
                </dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="text-[11px] text-muted-foreground">Aucun paramètre.</p>
        )}
      </div>
    </details>
  );
}

function ServerTools({ server }: { server: McpServer }) {
  if (server.tools.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-border px-3 py-2 text-xs text-muted-foreground">
        Outils non recensés : le serveur n'a jamais répondu.
      </p>
    );
  }

  return (
    <section>
      <h3 className="mb-2 flex items-center gap-2 text-sm font-medium">
        <Wrench className="size-4" />
        Outils exposés
      </h3>
      <div className="space-y-1.5">
        {server.tools.map((tool) => (
          <ToolEntry key={tool.name} tool={tool} />
        ))}
      </div>
    </section>
  );
}

function ServerResources({ resources }: { resources: McpResource[] }) {
  if (resources.length === 0) {
    return null;
  }

  return (
    <section>
      <h3 className="mb-2 flex items-center gap-2 text-sm font-medium">
        <Database className="size-4" />
        Ressources
      </h3>
      <div className="space-y-1.5">
        {resources.map((resource) => (
          <div
            key={resource.scheme}
            className="rounded-lg border border-border bg-muted/40 px-3 py-2"
          >
            <p className="flex items-baseline gap-2 font-mono text-xs font-semibold">
              {resource.scheme}
              <span className="font-sans text-[11px] font-normal text-muted-foreground">
                {resource.count} ressources
              </span>
            </p>
            <p className="mt-0.5 text-[11px] leading-4 text-muted-foreground">
              {resource.summary}
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}

function ServerNotes({ notes }: { notes: string[] }) {
  if (notes.length === 0) {
    return null;
  }

  return (
    <details className="group rounded-xl border border-border bg-muted/50">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2 text-sm font-medium">
        <span>Limites et remarques</span>
        <ChevronDown className="size-4 transition-transform group-open:rotate-180" />
      </summary>
      <ul className="space-y-2 border-t border-border p-3">
        {notes.map((note) => (
          <li
            key={note}
            className="text-xs leading-5 text-muted-foreground before:mr-2 before:text-border before:content-['—']"
          >
            {note}
          </li>
        ))}
      </ul>
    </details>
  );
}

function ServerCard({ server }: { server: McpServer }) {
  const { check } = server;

  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand text-brand-foreground">
            <Plug className="size-5" />
          </div>
          <div className="min-w-0">
            <h2 className="truncate font-semibold">{server.name}</h2>
            <p className="truncate text-xs text-muted-foreground">
              {server.purpose}
            </p>
          </div>
        </div>
        <Badge status={check.status} />
      </div>

      <div className="mt-4 space-y-4">
        {server.detail && (
          <p className="text-xs leading-5 text-muted-foreground">
            {server.detail}
          </p>
        )}

        <ServerFacts server={server} />

        {check.dependencies.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {check.dependencies.map((dependency) => (
              <DependencyChip key={dependency.key} dependency={dependency} />
            ))}
          </div>
        )}

        {check.status === "stopped" ? (
          <p className="rounded-lg bg-muted px-3 py-2 text-xs text-muted-foreground">
            Serveur catalogué mais jamais démarré : port fermé. MCP en WIP, pas une
            panne.
          </p>
        ) : (
          check.error && (
            <p className="rounded-lg bg-error/10 px-3 py-2 text-xs text-error">
              {check.error}
            </p>
          )
        )}

        <ServerMetadata server={server} />
        <ServerTools server={server} />
        <ServerResources resources={server.resources} />
        <ServerNotes notes={server.notes} />
      </div>
    </Card>
  );
}

export function McpsView() {
  const { data, error } = useMcps();

  return (
    <div>
      {error && !data?.servers.length ? (
        <Empty>{error}</Empty>
      ) : !data ? (
        <div className="py-16 text-center text-sm text-muted-foreground">
          Sondage des serveurs MCP…
        </div>
      ) : data.servers.length === 0 ? (
        <Empty>Aucun serveur MCP catalogué.</Empty>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          {data.servers.map((server) => (
            <ServerCard key={server.id} server={server} />
          ))}
        </div>
      )}
    </div>
  );
}
