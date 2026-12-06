type HealthStatus = "healthy" | "degraded" | "down" | "unknown";

export interface Service {
  id: string;
  name: string;
  role: string;
  category: string;
  url: string;
  favicon_url: string | null;
}

export interface Check {
  id: string;
  status: HealthStatus;
  status_code: number | null;
  latency_ms: number;
  error: string | null;
}

interface Filesystem {
  mount: string;
  total: number;
  used: number;
  filesystem: string;
}

interface Power {
  model: string;
  capacity: number | null;
  status: string;
  ac_connected: boolean;
}

export interface Host {
  hostname: string;
  os: string;
  model: string;
  kernel: string;
  cpu_model: string;
  cpu_temperature: number | null;
  cpu_count: number;
  load_1m: number;
  load_5m: number;
  load_15m: number;
  memory_total: number;
  memory_used: number;
  swap_total: number;
  swap_used: number;
  filesystems: Filesystem[];
  power: Power | null;
  uptime_seconds: number;
}

interface AgentSystem {
  os: string;
  kernel: string;
  architecture: string;
  model: string;
  uptime_seconds: number;
}

interface AgentCpu {
  model: string;
  physical_cores: number | null;
  logical_cores: number;
  usage_percent: number | null;
  load_1m: number;
  temperature_c: number | null;
}

interface AgentMemory {
  total_bytes: number;
  used_bytes: number;
  usage_percent: number | null;
}

interface AgentGpu {
  id: string;
  name: string;
  vendor: string;
  driver_version: string;
  memory_total_bytes: number;
  memory_used_bytes: number;
  utilization_percent: number | null;
  temperature_c: number | null;
  power_watts: number | null;
}

interface AgentFilesystem {
  mountpoint: string;
  device: string;
  filesystem: string;
  total_bytes: number;
  used_bytes: number;
  usage_percent: number | null;
}

interface AgentBattery {
  id: string;
  model: string;
  status: string;
  capacity_percent: number | null;
}

interface AgentPower {
  ac_connected: boolean;
  batteries: AgentBattery[];
}

export interface AgentMetrics {
  system: AgentSystem;
  cpu: AgentCpu;
  memory: AgentMemory;
  swap: AgentMemory;
  gpus: AgentGpu[];
  filesystems: AgentFilesystem[];
  power: AgentPower | null;
}

export interface MachineStatus {
  id: string;
  name: string;
  address: string;
  source: string;
  status: "online" | "offline";
  error: string | null;
  metrics: AgentMetrics | null;
}

export interface DashboardData {
  services: Service[];
  checks: Check[];
  host: Host;
  machines: MachineStatus[];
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

function nullableNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function array(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function parseAgentMemory(value: unknown): AgentMemory {
  const memory = object(value);

  return {
    total_bytes: number(memory.total_bytes),
    used_bytes: number(memory.used_bytes),
    usage_percent: nullableNumber(memory.usage_percent),
  };
}

function parseAgentMetrics(value: unknown): AgentMetrics | null {
  const root = object(value);
  if (text(root.schema_version) !== "1.0") {
    return null;
  }

  const system = object(root.system);
  const operatingSystem = object(system.os);
  const cpu = object(root.cpu);
  const power = object(root.power);

  return {
    system: {
      os: text(operatingSystem.pretty_name),
      kernel: text(system.kernel),
      architecture: text(system.architecture),
      model: text(system.model),
      uptime_seconds: number(system.uptime_seconds),
    },
    cpu: {
      model: text(cpu.model),
      physical_cores: nullableNumber(cpu.physical_cores),
      logical_cores: number(cpu.logical_cores),
      usage_percent: nullableNumber(cpu.usage_percent),
      load_1m: number(cpu.load_1m),
      temperature_c: nullableNumber(cpu.temperature_c),
    },
    memory: parseAgentMemory(root.memory),
    swap: parseAgentMemory(root.swap),
    gpus: array(root.gpus).map((value) => {
      const gpu = object(value);
      return {
        id: text(gpu.id),
        name: text(gpu.name),
        vendor: text(gpu.vendor),
        driver_version: text(gpu.driver_version),
        memory_total_bytes: number(gpu.memory_total_bytes),
        memory_used_bytes: number(gpu.memory_used_bytes),
        utilization_percent: nullableNumber(gpu.utilization_percent),
        temperature_c: nullableNumber(gpu.temperature_c),
        power_watts: nullableNumber(gpu.power_watts),
      };
    }),
    filesystems: array(root.filesystems)
      .map((value) => {
        const filesystem = object(value);
        return {
          mountpoint: text(filesystem.mountpoint),
          device: text(filesystem.device),
          filesystem: text(filesystem.filesystem),
          total_bytes: number(filesystem.total_bytes),
          used_bytes: number(filesystem.used_bytes),
          usage_percent: nullableNumber(filesystem.usage_percent),
        };
      })
      .filter((filesystem) => filesystem.mountpoint.length > 0),
    power:
      Object.keys(power).length > 0
        ? {
            ac_connected: power.ac_connected === true,
            batteries: array(power.batteries).map((value) => {
              const battery = object(value);
              return {
                id: text(battery.id),
                model: text(battery.model, "Batterie"),
                status: text(battery.status),
                capacity_percent: nullableNumber(battery.capacity_percent),
              };
            }),
          }
        : null,
  };
}

function parseServices(value: unknown): Service[] {
  return array(value)
    .map((value) => {
      const service = object(value);
      return {
        id: text(service.id),
        name: text(service.name, "Service"),
        role: text(service.role),
        category: text(service.category, "Autres"),
        url: text(service.url),
        favicon_url: text(service.favicon_url) || null,
      };
    })
    .filter((service) => service.id.length > 0 && service.url.length > 0);
}

function parseChecks(value: unknown): Check[] {
  return array(value).map((value) => {
    const check = object(value);
    const rawStatus = text(check.status);
    const status: HealthStatus = ["healthy", "degraded", "down"].includes(
      rawStatus,
    )
      ? (rawStatus as HealthStatus)
      : "unknown";

    return {
      id: text(check.id),
      status,
      status_code:
        typeof check.status_code === "number" ? check.status_code : null,
      latency_ms: number(check.latency_ms),
      error: text(check.error) || null,
    };
  });
}

function parseMachines(value: unknown): MachineStatus[] {
  return array(value)
    .map((value) => {
      const machine = object(value);
      const status: MachineStatus["status"] =
        machine.status === "online" ? "online" : "offline";

      return {
        id: text(machine.id),
        name: text(machine.name, "Machine"),
        address: text(machine.address),
        source: text(machine.source),
        status,
        error: text(machine.error) || null,
        metrics: parseAgentMetrics(machine.metrics),
      };
    })
    .filter((machine) => machine.id.length > 0);
}

function parseHost(value: unknown): Host {
  const host = object(value);
  const rawPower = object(host.power);

  return {
    hostname: text(host.hostname, "Hôte"),
    os: text(host.os),
    model: text(host.model),
    kernel: text(host.kernel),
    cpu_model: text(host.cpu_model),
    cpu_temperature: nullableNumber(host.cpu_temperature),
    cpu_count: number(host.cpu_count),
    load_1m: number(host.load_1m),
    load_5m: number(host.load_5m),
    load_15m: number(host.load_15m),
    memory_total: number(host.memory_total),
    memory_used: number(host.memory_used),
    swap_total: number(host.swap_total),
    swap_used: number(host.swap_used),
    filesystems: array(host.filesystems)
      .map((value) => {
        const filesystem = object(value);
        return {
          mount: text(filesystem.mount),
          total: number(filesystem.total),
          used: number(filesystem.used),
          filesystem: text(filesystem.filesystem),
        };
      })
      .filter((filesystem) => filesystem.mount.length > 0),
    power:
      Object.keys(rawPower).length > 0
        ? {
            model: text(rawPower.model, "Batterie"),
            capacity: nullableNumber(rawPower.capacity),
            status: text(rawPower.status),
            ac_connected: rawPower.ac_connected === true,
          }
        : null,
    uptime_seconds: number(host.uptime_seconds),
  };
}

function parseDashboard(value: unknown): DashboardData {
  const root = object(value);

  return {
    services: parseServices(root.services),
    checks: parseChecks(root.checks),
    host: parseHost(root.host),
    machines: parseMachines(root.machines),
    generated_at: number(root.generated_at),
  };
}

export async function fetchDashboard(
  signal?: AbortSignal,
): Promise<DashboardData | null> {
  const response = await fetch("/api/status", { signal });

  if (response.status === 503) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }

  return parseDashboard(await response.json());
}

export async function refreshDashboard(): Promise<DashboardData> {
  const signal = AbortSignal.timeout(20_000);
  const response = await fetch("/api/status/refresh", { method: "POST", signal });
  if (response.status !== 202) {
    throw new Error(`HTTP ${response.status}`);
  }
  const baseline = nullableNumber(object(await response.json()).generated_at);

  while (true) {
    const dashboard = await fetchDashboard(signal);
    if (dashboard && (baseline === null || dashboard.generated_at > baseline)) {
      return dashboard;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
}

export function faviconFor(service: Service): string {
  if (service.favicon_url) {
    return service.favicon_url;
  }

  try {
    return `${new URL(service.url).origin}/favicon.ico`;
  } catch {
    return "/favicon.svg";
  }
}
