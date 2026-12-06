export type McpStatus = "healthy" | "degraded" | "down" | "stopped" | "unknown";

export interface McpParam {
  name: string;
  type: string;
  required: boolean;
  defaultValue: string;
  description: string;
}

export interface McpTool {
  name: string;
  summary: string;
  detail: string;
  duration: string;
  params: McpParam[];
}

export interface McpResource {
  scheme: string;
  count: number;
  summary: string;
}

export interface McpDependency {
  key: string;
  label: string;
  critical: boolean;
  ok: boolean;
}

export interface McpFact {
  key: string;
  label: string;
  value: string;
}

export interface McpCheck {
  status: McpStatus;
  status_code: number | null;
  latency_ms: number;
  checked_at: number;
  error: string | null;
  dependencies: McpDependency[];
  facts: McpFact[];
}

export interface McpServer {
  id: string;
  name: string;
  purpose: string;
  detail: string;
  host: string;
  state: "deployed" | "declared";
  transport: "http" | "stdio";
  url: string;
  health_url: string;
  repository: string;
  service_url: string;
  service_label: string;
  tools: McpTool[];
  resources: McpResource[];
  notes: string[];
  check: McpCheck;
}

export interface McpsData {
  servers: McpServer[];
  error: string | null;
  generated_at: number;
}

type UnknownObject = Record<string, unknown>;

function object(value: unknown): UnknownObject {
  return typeof value === "object" && value !== null
    ? (value as UnknownObject)
    : {};
}

function text(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function number(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function array(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function parseParams(value: unknown): McpParam[] {
  return array(value)
    .map((item) => {
      const param = object(item);
      return {
        name: text(param.name),
        type: text(param.type, "string"),
        required: param.required === true,
        defaultValue: text(param.default),
        description: text(param.description),
      };
    })
    .filter((param) => param.name.length > 0);
}

function parseTools(value: unknown): McpTool[] {
  return array(value)
    .map((item) => {
      const tool = object(item);
      return {
        name: text(tool.name),
        summary: text(tool.summary),
        detail: text(tool.detail),
        duration: text(tool.duration),
        params: parseParams(tool.params),
      };
    })
    .filter((tool) => tool.name.length > 0);
}

function parseResources(value: unknown): McpResource[] {
  return array(value)
    .map((item) => {
      const resource = object(item);
      return {
        scheme: text(resource.scheme),
        count: number(resource.count),
        summary: text(resource.summary),
      };
    })
    .filter((resource) => resource.scheme.length > 0);
}

function parseCheck(value: unknown): McpCheck {
  const check = object(value);
  const rawStatus = text(check.status);
  const status: McpStatus = [
    "healthy",
    "degraded",
    "down",
    "stopped",
  ].includes(rawStatus)
    ? (rawStatus as McpStatus)
    : "unknown";

  return {
    status,
    status_code:
      typeof check.status_code === "number" ? check.status_code : null,
    latency_ms: number(check.latency_ms),
    checked_at: number(check.checked_at),
    error: text(check.error) || null,
    dependencies: array(check.dependencies)
      .map((item) => {
        const dependency = object(item);
        return {
          key: text(dependency.key),
          label: text(dependency.label),
          critical: dependency.critical !== false,
          ok: dependency.ok === true,
        };
      })
      .filter((dependency) => dependency.key.length > 0),
    facts: array(check.facts)
      .map((item) => {
        const fact = object(item);
        return {
          key: text(fact.key),
          label: text(fact.label),
          value: text(fact.value),
        };
      })
      .filter((fact) => fact.key.length > 0 && fact.value.length > 0),
  };
}

function parseServer(value: unknown): McpServer | null {
  const server = object(value);
  const id = text(server.id);
  const name = text(server.name);
  if (!id || !name) {
    return null;
  }

  return {
    id,
    name,
    purpose: text(server.purpose),
    detail: text(server.detail),
    host: text(server.host),
    state: server.state === "declared" ? "declared" : "deployed",
    transport: server.transport === "stdio" ? "stdio" : "http",
    url: text(server.url),
    health_url: text(server.health_url),
    repository: text(server.repository),
    service_url: text(server.service_url),
    service_label: text(server.service_label, "Interface associée"),
    tools: parseTools(server.tools),
    resources: parseResources(server.resources),
    notes: array(server.notes).filter(
      (note): note is string => typeof note === "string" && note.length > 0,
    ),
    check: parseCheck(server.check),
  };
}

function parseMcps(value: unknown): McpsData {
  const root = object(value);

  return {
    servers: array(root.servers)
      .map(parseServer)
      .filter((server): server is McpServer => server !== null),
    error: text(root.error) || null,
    generated_at: number(root.generated_at),
  };
}

export async function fetchMcps(
  force = false,
  signal?: AbortSignal,
): Promise<McpsData> {
  const query = force ? "?refresh=1" : "";
  const response = await fetch(`/api/mcps${query}`, { signal });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return parseMcps(await response.json());
}
