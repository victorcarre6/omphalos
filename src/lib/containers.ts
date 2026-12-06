type ContainerState =
  | "created"
  | "running"
  | "paused"
  | "restarting"
  | "removing"
  | "exited"
  | "dead"
  | "unknown";

export interface ContainerMount {
  type: string;
  destination: string;
  read_only: boolean;
}

export interface ContainerInfo {
  id: string;
  name: string;
  image: string;
  state: ContainerState;
  status: string;
  health: string;
  uptime_seconds: number | null;
  exit_code: number | null;
  oom_killed: boolean;
  restart_count: number;
  restart_policy: string;
  ports: string[];
  networks: string[];
  mounts: ContainerMount[];
  memory_limit: number;
  cpu_limit: number;
  logs: string;
  log_error: string | null;
}

export interface ContainersData {
  containers: ContainerInfo[];
  error: string | null;
  generated_at: number;
}

type UnknownObject = Record<string, unknown>;

function object(value: unknown): UnknownObject {
  return typeof value === "object" && value !== null
    ? (value as UnknownObject)
    : {};
}

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function number(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function nullableNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
}

function parseState(value: unknown): ContainerState {
  const state = text(value);
  const knownStates: ContainerState[] = [
    "created",
    "running",
    "paused",
    "restarting",
    "removing",
    "exited",
    "dead",
  ];
  return knownStates.includes(state as ContainerState)
    ? (state as ContainerState)
    : "unknown";
}

function parseMounts(value: unknown): ContainerMount[] {
  if (!Array.isArray(value)) {
    return [];
  }

  return value.map((item) => {
    const mount = object(item);
    return {
      type: text(mount.type),
      destination: text(mount.destination),
      read_only: mount.read_only === true,
    };
  });
}

function parseContainer(value: unknown): ContainerInfo | null {
  const container = object(value);
  const id = text(container.id);
  const name = text(container.name);
  if (!id || !name) {
    return null;
  }

  return {
    id,
    name,
    image: text(container.image),
    state: parseState(container.state),
    status: text(container.status),
    health: text(container.health),
    uptime_seconds: nullableNumber(container.uptime_seconds),
    exit_code: nullableNumber(container.exit_code),
    oom_killed: container.oom_killed === true,
    restart_count: number(container.restart_count),
    restart_policy: text(container.restart_policy),
    ports: strings(container.ports),
    networks: strings(container.networks),
    mounts: parseMounts(container.mounts),
    memory_limit: number(container.memory_limit),
    cpu_limit: number(container.cpu_limit),
    logs: text(container.logs),
    log_error: text(container.log_error) || null,
  };
}

function parseContainers(value: unknown): ContainersData {
  const root = object(value);
  const rawContainers = Array.isArray(root.containers) ? root.containers : [];

  return {
    containers: rawContainers
      .map(parseContainer)
      .filter((container): container is ContainerInfo => container !== null),
    error: text(root.error) || null,
    generated_at: number(root.generated_at),
  };
}

export async function fetchContainers(
  force = false,
  signal?: AbortSignal,
): Promise<ContainersData> {
  const query = force ? "?refresh=1" : "";
  const response = await fetch(`/api/containers${query}`, { signal });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return parseContainers(await response.json());
}
