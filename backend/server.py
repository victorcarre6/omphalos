from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import socket
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from backend.argos import ARGOS_PREFIXES, collect_history, collect_progress
from backend.docker_client import DOCKER_CACHE, collect_inventory, summarize_inventory
from backend.mcps import MCP_CACHE
from backend.snapshots import SnapshotSource, SnapshotStore


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("OMPHALOS_CONFIG", ROOT / "config/services.local.toml"))
MACHINES_CONFIG_PATH = Path(
    os.environ.get("OMPHALOS_MACHINES_CONFIG", ROOT / "config/machines.local.toml")
)
STATIC_PATH = Path(os.environ.get("OMPHALOS_STATIC", ROOT / "dist"))
PORT = int(os.environ.get("OMPHALOS_PORT", "8080"))
PROBE_TIMEOUT = float(os.environ.get("OMPHALOS_PROBE_TIMEOUT", "2.5"))
CACHE_SECONDS = float(os.environ.get("OMPHALOS_CACHE_SECONDS", "10"))
SNAPSHOT_DB = Path(os.environ.get(
    "OMPHALOS_SNAPSHOT_DB", Path.home() / ".local/state/omphalos/snapshots.sqlite3"
))
PROC_PATH = Path(os.environ.get("OMPHALOS_PROC_PATH", "/proc"))
HOST_PATH = Path(os.environ.get("OMPHALOS_HOST_PATH", "/"))
MAX_AGENT_RESPONSE_BYTES = 1024 * 1024
KIOSK_CONTROL_URL = os.environ.get("OMPHALOS_KIOSK_URL", "").rstrip("/")
KIOSK_SWITCH_TIMEOUT = 22.0  # kiosk-control.py allows 20 s for kioskctl
KIOSK_CONTROL_TOKEN = os.environ.get("OMPHALOS_KIOSK_TOKEN", "")
KIOSK_VIEWS = {"live", "resources", "logs", "health"}
MACHINE_CONTROL_TOKEN = os.environ.get("OMPHALOS_MACHINE_TOKEN", "")
MAX_KIOSK_RESPONSE_BYTES = 4096
MAX_REQUEST_BYTES = 1024


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    role: str
    category: str
    url: str
    health_url: str
    favicon_url: str | None = None


@dataclass(frozen=True)
class Machine:
    id: str
    name: str
    address: str
    source: str
    metrics_url: str | None = None
    mount_path: str | None = None


def _text(value: Any, default: str = "") -> str:
    return value.strip() if isinstance(value, str) and value.strip() else default


def _http_url(value: Any) -> str:
    text = _text(value)
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        return ""
    return text if parsed.scheme in {"http", "https"} and parsed.netloc else ""


def _favicon_url(value: Any) -> str:
    text = _text(value)
    if text.startswith("/") and not text.startswith("//"):
        return text
    return _http_url(text)


def _catalog(path: Path, key: str) -> list:
    payload = tomllib.loads(path.read_text(encoding="utf-8"))
    items = payload.get(key)
    if not isinstance(items, list):
        raise ValueError(f"Invalid {key} catalog")
    return items


def load_services(path: Path = CONFIG_PATH) -> list[Service]:
    try:
        return _parse_services(_catalog(path, "services"))
    except (OSError, ValueError):
        return []


def _parse_services(items: list) -> list[Service]:
    result: list[Service] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        url = _http_url(raw.get("url"))
        name = _text(raw.get("name"))
        service_id = _text(raw.get("id"), name.lower().replace(" ", "-"))
        if not url or not name or not service_id or service_id in seen:
            continue
        seen.add(service_id)
        result.append(
            Service(
                id=service_id,
                name=name,
                role=_text(raw.get("role"), "Service du réseau local"),
                category=_text(raw.get("category"), "Autres"),
                url=url,
                health_url=_http_url(raw.get("health_url")) or url,
                favicon_url=_favicon_url(raw.get("favicon_url")) or None,
            )
        )
    return result


def load_machines(path: Path = MACHINES_CONFIG_PATH) -> list[Machine]:
    try:
        return _parse_machines(_catalog(path, "machines"))
    except (OSError, ValueError):
        return []


def _parse_machines(items: list) -> list[Machine]:
    result: list[Machine] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name"))
        machine_id = _text(raw.get("id"), name.lower().replace(" ", "-"))
        address = _text(raw.get("address"))
        source = _text(raw.get("source"))
        metrics_url = _http_url(raw.get("metrics_url")) or None
        mount_path = _text(raw.get("mount_path")) or None
        if not machine_id or not name or not address or machine_id in seen:
            continue
        if source not in {"local", "relay", "mount"}:
            continue
        if source == "relay" and not metrics_url:
            continue
        if source == "mount" and (not mount_path or not mount_path.startswith("/")):
            continue
        seen.add(machine_id)
        result.append(
            Machine(
                id=machine_id,
                name=name,
                address=address,
                source=source,
                metrics_url=metrics_url,
                mount_path=mount_path,
            )
        )
    return result


def probe(service: Service) -> dict[str, Any]:
    started = time.monotonic()
    request = urllib.request.Request(
        service.health_url,
        method="GET",
        headers={"User-Agent": "Omphalos/1.0", "Accept": "*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT) as response:
            status_code = response.status
        status = "healthy" if status_code < 400 else "degraded"
        error = None
    except urllib.error.HTTPError as exc:
        status_code = exc.code
        status = "degraded" if exc.code < 500 else "down"
        error = f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        status_code = None
        status = "down"
        error = str(getattr(exc, "reason", exc))
    return {
        "id": service.id,
        "status": status,
        "status_code": status_code,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "checked_at": int(time.time()),
        "error": error,
    }


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _os_name() -> str:
    values: dict[str, str] = {}
    for line in _read(HOST_PATH / "etc/os-release").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip('"')
    return values.get("PRETTY_NAME", values.get("NAME", "Linux"))


def _cpu_info() -> tuple[str, float | None]:
    model = ""
    for line in _read(PROC_PATH / "cpuinfo").splitlines():
        if line.lower().startswith("model name") and ":" in line:
            model = line.split(":", 1)[1].strip()
            break
    temperatures: list[float] = []
    for zone in (HOST_PATH / "sys/class/thermal").glob("thermal_zone*"):
        zone_type = _read(zone / "type").lower()
        if not any(label in zone_type for label in ("cpu", "pkg", "x86")):
            continue
        try:
            value = float((zone / "temp").read_text().strip()) / 1000
            if 0 < value < 150:
                temperatures.append(value)
        except (OSError, ValueError):
            pass
    for hwmon in (HOST_PATH / "sys/class/hwmon").glob("hwmon*"):
        if _read(hwmon / "name").lower() not in {"coretemp", "k10temp", "zenpower"}:
            continue
        for path in hwmon.glob("temp*_input"):
            try:
                value = float(path.read_text().strip()) / 1000
                if 0 < value < 150:
                    temperatures.append(value)
            except (OSError, ValueError):
                pass
    return model, round(max(temperatures), 1) if temperatures else None


def _filesystems() -> list[dict[str, Any]]:
    types: dict[str, str] = {}
    for line in _read(PROC_PATH / "1/mounts").splitlines():
        fields = line.split()
        if len(fields) >= 3:
            types[fields[1].replace("\\040", " ")] = fields[2]
    result: list[dict[str, Any]] = []
    for mount in ("/", "/home", "/tmp", "/var"):
        path = HOST_PATH if mount == "/" else HOST_PATH / mount.lstrip("/")
        try:
            usage = shutil.disk_usage(path)
        except OSError:
            continue
        result.append(
            {
                "mount": mount,
                "total": usage.total,
                "used": usage.used,
                "filesystem": types.get(mount, ""),
            }
        )
    return result


def _power() -> dict[str, Any] | None:
    root = HOST_PATH / "sys/class/power_supply"
    batteries = sorted(root.glob("BAT*"))
    if not batteries:
        return None
    battery = batteries[0]
    connected = any(_read(path) == "1" for path in root.glob("*/online"))
    try:
        capacity: int | None = int(_read(battery / "capacity"))
    except ValueError:
        capacity = None
    return {
        "model": _read(battery / "model_name") or battery.name,
        "capacity": capacity,
        "status": _read(battery / "status") or "Unknown",
        "ac_connected": connected,
    }


def host_metrics() -> dict[str, Any]:
    memory_total = memory_available = swap_total = swap_free = 0
    try:
        values: dict[str, int] = {}
        for line in (PROC_PATH / "meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            values[key] = int(value.strip().split()[0]) * 1024
        memory_total = values.get("MemTotal", 0)
        memory_available = values.get("MemAvailable", 0)
        swap_total = values.get("SwapTotal", 0)
        swap_free = values.get("SwapFree", 0)
    except (OSError, ValueError):
        pass
    try:
        uptime = float((PROC_PATH / "uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        uptime = 0
    try:
        raw_load = (PROC_PATH / "loadavg").read_text().split()[:3]
        parsed_load = [float(value) for value in raw_load]
    except (OSError, ValueError):
        parsed_load = []
    load = (parsed_load + [0.0, 0.0, 0.0])[:3]
    cpu_model, cpu_temperature = _cpu_info()
    product_name = _read(HOST_PATH / "sys/class/dmi/id/product_name")
    product_version = _read(HOST_PATH / "sys/class/dmi/id/product_version")
    return {
        "hostname": os.environ.get("OMPHALOS_HOSTNAME") or socket.gethostname(),
        "os": _os_name(),
        "model": " · ".join(
            dict.fromkeys(value for value in (product_name, product_version) if value)
        ),
        "kernel": _read(PROC_PATH / "sys/kernel/osrelease"),
        "cpu_model": cpu_model,
        "cpu_temperature": cpu_temperature,
        "cpu_count": os.cpu_count() or 1,
        "load_1m": round(load[0], 2),
        "load_5m": round(load[1], 2),
        "load_15m": round(load[2], 2),
        "memory_total": memory_total,
        "memory_used": max(0, memory_total - memory_available),
        "swap_total": swap_total,
        "swap_used": max(0, swap_total - swap_free),
        "filesystems": _filesystems(),
        "power": _power(),
        "uptime_seconds": round(uptime),
    }


def _local_agent_metrics(host: dict[str, Any]) -> dict[str, Any]:
    memory_total = host["memory_total"]
    memory_used = host["memory_used"]
    swap_total = host["swap_total"]
    swap_used = host["swap_used"]
    host_power = host["power"]
    power = None
    if host_power:
        power = {
            "ac_connected": host_power["ac_connected"],
            "batteries": [
                {
                    "id": "BAT0",
                    "model": host_power["model"],
                    "status": host_power["status"],
                    "capacity_percent": host_power["capacity"],
                }
            ],
        }
    return {
        "schema_version": "1.0",
        "agent": {"name": "omphalos-local", "version": "1.0.0"},
        "collected_at": int(time.time()),
        "collection_duration_ms": 0,
        "system": {
            "hostname": host["hostname"],
            "os": {"pretty_name": host["os"]},
            "kernel": host["kernel"],
            "architecture": os.uname().machine,
            "model": host["model"],
            "uptime_seconds": host["uptime_seconds"],
        },
        "cpu": {
            "model": host["cpu_model"],
            "logical_cores": host["cpu_count"],
            "physical_cores": None,
            "usage_percent": None,
            "load_1m": host["load_1m"],
            "load_5m": host["load_5m"],
            "load_15m": host["load_15m"],
            "temperature_c": host["cpu_temperature"],
        },
        "memory": {
            "total_bytes": memory_total,
            "used_bytes": memory_used,
            "available_bytes": max(0, memory_total - memory_used),
            "usage_percent": (
                round(memory_used / memory_total * 100, 1) if memory_total else None
            ),
        },
        "swap": {
            "total_bytes": swap_total,
            "used_bytes": swap_used,
            "available_bytes": max(0, swap_total - swap_used),
            "usage_percent": (
                round(swap_used / swap_total * 100, 1) if swap_total else None
            ),
        },
        "gpus": [],
        "filesystems": [
            {
                "mountpoint": item["mount"],
                "device": None,
                "filesystem": item["filesystem"],
                "total_bytes": item["total"],
                "used_bytes": item["used"],
                "available_bytes": max(0, item["total"] - item["used"]),
                "usage_percent": (
                    round(item["used"] / item["total"] * 100, 1)
                    if item["total"]
                    else None
                ),
            }
            for item in host["filesystems"]
        ],
        "power": power,
        "capabilities": [
            "system",
            "cpu",
            "cpu_temperature",
            "memory",
            "swap",
            "filesystems",
            "power",
        ],
        "errors": [],
    }


def _mounted_storage_metrics(machine: Machine) -> dict[str, Any]:
    mountpoint = machine.mount_path or ""
    mounted = False
    device = filesystem = ""
    for line in _read(PROC_PATH / "1/mounts").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[1].replace("\\040", " ") == mountpoint:
            device, filesystem, mounted = fields[0], fields[2], True
            break
    if not mounted:
        raise OSError(f"{mountpoint} is not mounted on the host")
    path = HOST_PATH / mountpoint.lstrip("/")
    usage = shutil.disk_usage(path)
    return {
        "schema_version": "1.0",
        "agent": {"name": "omphalos-mount-observer", "version": "1.0.0"},
        "collected_at": int(time.time()),
        "collection_duration_ms": 0,
        "system": {
            "hostname": machine.name.lower(),
            "os": {"pretty_name": "Stockage monté sur l'hôte"},
            "kernel": "",
            "architecture": "",
            "model": device,
            "uptime_seconds": 0,
        },
        "cpu": {
            "model": "",
            "logical_cores": 0,
            "physical_cores": None,
            "usage_percent": None,
            "load_1m": 0,
            "load_5m": 0,
            "load_15m": 0,
            "temperature_c": None,
        },
        "memory": {
            "total_bytes": 0,
            "used_bytes": 0,
            "available_bytes": 0,
            "usage_percent": None,
        },
        "swap": {
            "total_bytes": 0,
            "used_bytes": 0,
            "available_bytes": 0,
            "usage_percent": None,
        },
        "gpus": [],
        "filesystems": [
            {
                "mountpoint": mountpoint,
                "device": device,
                "filesystem": filesystem,
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "available_bytes": usage.free,
                "usage_percent": (
                    round(usage.used / usage.total * 100, 1) if usage.total else None
                ),
            }
        ],
        "power": None,
        "capabilities": ["system", "filesystems"],
        "errors": [],
    }


def collect_machine(machine: Machine, host: dict[str, Any]) -> dict[str, Any]:
    started = time.monotonic()
    checked_at = int(time.time())
    if machine.source == "local":
        return {
            "id": machine.id,
            "name": machine.name,
            "address": machine.address,
            "source": machine.source,
            "status": "online",
            "latency_ms": 0,
            "checked_at": checked_at,
            "error": None,
            "metrics": _local_agent_metrics(host),
        }
    if machine.source == "mount":
        try:
            metrics = _mounted_storage_metrics(machine)
            status, error = "online", None
        except OSError as exc:
            metrics, status, error = None, "offline", str(exc)
        return {
            "id": machine.id,
            "name": machine.name,
            "address": machine.address,
            "source": machine.source,
            "status": status,
            "latency_ms": round((time.monotonic() - started) * 1000),
            "checked_at": checked_at,
            "error": error,
            "metrics": metrics,
        }
    headers = {
        "User-Agent": "Omphalos/1.0",
        "Accept": "application/json",
        "Authorization": f"Bearer {MACHINE_CONTROL_TOKEN}",
    }
    request = urllib.request.Request(machine.metrics_url or "", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT) as response:
            body = response.read(MAX_AGENT_RESPONSE_BYTES + 1)
            if len(body) > MAX_AGENT_RESPONSE_BYTES:
                raise ValueError("agent response exceeds 1 MiB")
            metrics = json.loads(body)
            if not isinstance(metrics, dict) or metrics.get("schema_version") != "1.0":
                raise ValueError("unsupported metrics schema")
        status = "online"
        error = None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        metrics = None
        status = "offline"
        error = str(getattr(exc, "reason", exc))
    return {
        "id": machine.id,
        "name": machine.name,
        "address": machine.address,
        "source": machine.source,
        "status": status,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "checked_at": checked_at,
        "error": error,
        "metrics": metrics,
    }


def collect_status() -> dict[str, Any]:
    # catalogues et mesures locales
    services = _parse_services(_catalog(CONFIG_PATH, "services"))
    machines = _parse_machines(_catalog(MACHINES_CONFIG_PATH, "machines"))
    host = host_metrics()

    # sondes et machines en parallèle
    workers = min(12, max(1, len(services) + len(machines)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        check_futures = [pool.submit(probe, service) for service in services]
        machine_futures = [pool.submit(collect_machine, machine, host) for machine in machines]
        checks = [future.result() for future in check_futures]
        machine_status = [future.result() for future in machine_futures]

    return {
        "services": [asdict(service) for service in services],
        "checks": checks,
        "host": host,
        "machines": machine_status,
    }


def collect_argos(collector, prefix):
    for service in load_services(CONFIG_PATH):
        if service.id == "argos":
            return collector(service.url.rstrip("/"), prefix)
    raise ValueError("Argos is missing from the service catalog")


def snapshot_sources(store):
    sources = {
        "status": SnapshotSource(store, "status", collect_status, CACHE_SECONDS, 8),
        "docker": SnapshotSource(store, "docker", collect_inventory, 5, 3),
    }
    for mode, prefix in ARGOS_PREFIXES.items():
        for kind, collector, interval in (
            ("progress", collect_progress, 5),
            ("history", collect_history, 30),
        ):
            name = f"argos.{mode}.{kind}"
            sources[name] = SnapshotSource(
                store, name, partial(collect_argos, collector, prefix), interval, 3
            )
    return sources


def kiosk_control(method: str, view: str | None = None) -> dict[str, str]:
    """Lit ou modifie la vue du kiosk via le contrôleur hôte."""

    # configuration et requête
    if not KIOSK_CONTROL_URL or not KIOSK_CONTROL_TOKEN:
        raise RuntimeError("kiosk control is not configured")
    path = "/status" if method == "GET" else "/view"
    data = json.dumps({"view": view}).encode() if view else None
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {KIOSK_CONTROL_TOKEN}",
    }
    if data:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{KIOSK_CONTROL_URL}{path}",
        data=data,
        headers=headers,
        method=method,
    )

    # réponse bornée et validée
    timeout = KIOSK_SWITCH_TIMEOUT if method == "POST" else PROBE_TIMEOUT
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read(MAX_KIOSK_RESPONSE_BYTES + 1)
    if len(body) > MAX_KIOSK_RESPONSE_BYTES:
        raise ValueError("kiosk response exceeds 4 KiB")
    payload = json.loads(body)
    active_view = payload.get("view") if isinstance(payload, dict) else None
    if not isinstance(active_view, str) or active_view not in KIOSK_VIEWS:
        raise ValueError("invalid kiosk response")

    return {"view": active_view}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC_PATH), **kwargs)

    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            self._json({"status": "ok"})
            return
        if parsed.path == "/api/status":
            snapshot = self.server.snapshots["status"].read()
            data = snapshot.pop("data")
            if data is None:
                self._json({"error": "Status unavailable"}, status=503)
            else:
                self._json({**data, **snapshot})
            return
        if parsed.path == "/api/argos/status":
            self._json({
                mode: {
                    kind: self.server.snapshots[f"argos.{mode}.{kind}"].read()
                    for kind in ("progress", "history")
                }
                for mode in ARGOS_PREFIXES
            })
            return
        if parsed.path == "/api/containers":
            query = urllib.parse.parse_qs(parsed.query)
            snapshot = self.server.snapshots["docker"].read()
            if query.get("view") == ["summary"]:
                inventory = snapshot.pop("data")
                containers = summarize_inventory(inventory) if inventory is not None else None
                self._json({"containers": containers, **snapshot})
            else:
                self._json(DOCKER_CACHE.get(snapshot, force=query.get("refresh") == ["1"]))
            return
        if parsed.path == "/api/mcps":
            force = urllib.parse.parse_qs(parsed.query).get("refresh") == ["1"]
            self._json(MCP_CACHE.get(force=force))
            return
        if parsed.path == "/api/kiosk":
            try:
                self._json(kiosk_control("GET"))
            except (RuntimeError, ValueError, OSError, urllib.error.URLError) as exc:
                self._json({"error": str(exc)}, status=502)
            return
        if parsed.path.startswith("/api/"):
            self._json({"error": "not found"}, status=404)
            return
        path = STATIC_PATH / parsed.path.lstrip("/")
        if parsed.path != "/" and path.is_file():
            super().do_GET()
            return
        self.path = "/index.html"
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/status/refresh":
            baseline = self.server.snapshots["status"].request()
            self._json({"generated_at": baseline}, status=202)
            return
        if parsed.path != "/api/kiosk":
            self._json({"error": "not found"}, status=404)
            return
        if self.headers.get_content_type() != "application/json":
            self._json({"error": "content type must be application/json"}, status=415)
            return

        # charge utile bornée
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            view = payload.get("view") if isinstance(payload, dict) else None
        except (ValueError, json.JSONDecodeError):
            self._json({"error": "invalid request"}, status=400)
            return
        if not isinstance(view, str) or view not in KIOSK_VIEWS:
            self._json({"error": "invalid view"}, status=400)
            return

        # contrôle hôte
        try:
            result = kiosk_control("POST", view)
        except (RuntimeError, ValueError, OSError) as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            if not isinstance(reason, TimeoutError):
                self._json({"error": str(exc)}, status=502)
                return

            # un timeout n'indique pas si le contrôleur a activé la vue
            try:
                observed = kiosk_control("GET")
            except (RuntimeError, ValueError, OSError):
                observed = {}
            if observed.get("view") == view:
                self._json(observed)
            else:
                self._json({"error": "Kiosk switch outcome unknown", **observed}, status=504)
            return
        self._json(result)

    def log_message(self, message: str, *args: Any) -> None:
        print(f"{self.address_string()} - {message % args}", flush=True)


def main() -> None:
    SNAPSHOT_DB.parent.mkdir(parents=True, exist_ok=True)
    sources = snapshot_sources(SnapshotStore(SNAPSHOT_DB))
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.snapshots = sources
    for source in sources.values():
        source.start()
    print(f"Omphalos listening on :{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for source in sources.values():
            source.stop()


if __name__ == "__main__":
    main()
