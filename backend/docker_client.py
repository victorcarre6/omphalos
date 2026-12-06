from __future__ import annotations

import concurrent.futures
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from threading import Lock
from typing import Any


DOCKER_API_URL = os.environ.get("OMPHALOS_DOCKER_API_URL", "").rstrip("/")
DOCKER_TIMEOUT = float(os.environ.get("OMPHALOS_DOCKER_TIMEOUT", "2.5"))
DOCKER_CACHE_SECONDS = float(os.environ.get("OMPHALOS_DOCKER_CACHE_SECONDS", "5"))
LOG_TAIL_LINES = 20
MAX_LOG_BYTES = 64 * 1024
ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class DockerUnavailableError(RuntimeError):
    pass


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _get(path: str, *, max_bytes: int = 1024 * 1024) -> bytes:
    if not DOCKER_API_URL:
        raise DockerUnavailableError("Docker monitoring is not configured")

    request = urllib.request.Request(
        f"{DOCKER_API_URL}{path}",
        headers={"Accept": "application/json", "User-Agent": "Omphalos/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=DOCKER_TIMEOUT) as response:
            body = response.read(max_bytes + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DockerUnavailableError(str(getattr(exc, "reason", exc))) from exc

    if len(body) > max_bytes:
        raise DockerUnavailableError("Docker response exceeds the configured limit")
    return body


def _get_json(path: str) -> Any:
    try:
        return json.loads(_get(path))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DockerUnavailableError("Docker returned invalid JSON") from exc


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value or value.startswith("0001-"):
        return None

    normalized = value.rstrip("Z")
    if "." in normalized:
        base, fraction = normalized.split(".", 1)
        normalized = f"{base}.{fraction[:6]}"
    try:
        return datetime.fromisoformat(normalized).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _uptime_seconds(started_at: Any, running: bool) -> int | None:
    started = _parse_timestamp(started_at)
    if not running or started is None:
        return None
    return max(0, round((datetime.now(timezone.utc) - started).total_seconds()))


def _decode_logs(payload: bytes) -> str:
    chunks: list[bytes] = []
    offset = 0

    while offset + 8 <= len(payload):
        stream_type = payload[offset]
        size = int.from_bytes(payload[offset + 4 : offset + 8], "big")
        frame_end = offset + 8 + size
        if stream_type not in {0, 1, 2, 3} or frame_end > len(payload):
            chunks = [payload]
            break
        chunks.append(payload[offset + 8 : frame_end])
        offset = frame_end

    if not chunks and payload:
        chunks = [payload]

    text = b"".join(chunks).decode("utf-8", errors="replace")
    return ANSI_ESCAPE.sub("", text).strip()


def _container_logs(container_id: str) -> tuple[str, str | None]:
    query = urllib.parse.urlencode(
        {
            "stdout": "true",
            "stderr": "true",
            "timestamps": "true",
            "tail": str(LOG_TAIL_LINES),
        }
    )
    safe_id = urllib.parse.quote(container_id, safe="")
    try:
        payload = _get(
            f"/containers/{safe_id}/logs?{query}",
            max_bytes=MAX_LOG_BYTES,
        )
        return _decode_logs(payload), None
    except DockerUnavailableError as exc:
        return "", str(exc)


def _ports(summary: dict[str, Any]) -> list[str]:
    result: list[str] = []
    for port in _list(summary.get("Ports")):
        item = _object(port)
        private = item.get("PrivatePort")
        public = item.get("PublicPort")
        protocol = item.get("Type", "tcp")
        if not isinstance(private, int):
            continue
        result.append(
            f"{public}:{private}/{protocol}"
            if isinstance(public, int)
            else f"{private}/{protocol}"
        )
    return sorted(result)


def _mounts(summary: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for mount in _list(summary.get("Mounts")):
        item = _object(mount)
        result.append(
            {
                "type": str(item.get("Type", "")),
                "destination": str(item.get("Destination", "")),
                "read_only": item.get("RW") is False,
            }
        )
    return result


def container_brief(summary: dict[str, Any]) -> dict[str, Any]:
    container_id = str(summary.get("Id", ""))
    names = _list(summary.get("Names"))
    return {
        "id": container_id[:12],
        "name": str(names[0]).lstrip("/") if names else container_id[:12],
        "image": str(summary.get("Image", "")),
        "state": str(summary.get("State", "unknown")),
        "status": str(summary.get("Status", "")),
    }


def _container_details(summary: dict[str, Any]) -> dict[str, Any]:
    container_id = str(summary.get("Id", ""))
    safe_id = urllib.parse.quote(container_id, safe="")
    inspect = _object(_get_json(f"/containers/{safe_id}/json"))
    state = _object(inspect.get("State"))
    health = _object(state.get("Health"))
    host_config = _object(inspect.get("HostConfig"))
    restart_policy = _object(host_config.get("RestartPolicy"))
    network_settings = _object(inspect.get("NetworkSettings"))
    networks = _object(network_settings.get("Networks"))
    running = state.get("Running") is True
    logs, log_error = _container_logs(container_id)
    nano_cpus = host_config.get("NanoCpus")
    memory_limit = host_config.get("Memory")

    return {
        **container_brief(summary),
        "state": str(state.get("Status", summary.get("State", "unknown"))),
        "health": str(health.get("Status", "none")),
        "uptime_seconds": _uptime_seconds(state.get("StartedAt"), running),
        "exit_code": state.get("ExitCode")
        if isinstance(state.get("ExitCode"), int)
        else None,
        "oom_killed": state.get("OOMKilled") is True,
        "restart_count": inspect.get("RestartCount", 0),
        "restart_policy": str(restart_policy.get("Name", "")),
        "ports": _ports(summary),
        "networks": sorted(networks.keys()),
        "mounts": _mounts(summary),
        "memory_limit": memory_limit if isinstance(memory_limit, int) else 0,
        "cpu_limit": nano_cpus / 1_000_000_000 if isinstance(nano_cpus, int) else 0,
        "logs": logs,
        "log_error": log_error,
    }


def _container_details_safe(summary: dict[str, Any]) -> dict[str, Any]:
    try:
        return _container_details(summary)
    except DockerUnavailableError as exc:
        return {
            **container_brief(summary),
            "health": "none",
            "uptime_seconds": None,
            "exit_code": None,
            "oom_killed": False,
            "restart_count": 0,
            "restart_policy": "",
            "ports": _ports(summary),
            "networks": [],
            "mounts": _mounts(summary),
            "memory_limit": 0,
            "cpu_limit": 0,
            "logs": "",
            "log_error": str(exc),
        }


def collect_inventory() -> list[dict[str, Any]]:
    summaries = _get_json("/containers/json?all=true")
    if not isinstance(summaries, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("Id"), str) or not item["Id"]
        for item in summaries
    ):
        raise DockerUnavailableError("Docker returned an invalid container list")

    # seuls les champs nécessaires aux deux vues sont persistés
    inventory = []
    for item in summaries:
        summary = {
            key: item[key] for key in ("Id", "Names", "Image", "State", "Status")
            if key in item
        }
        summary["Ports"] = [
            {key: port[key] for key in ("PrivatePort", "PublicPort", "Type") if key in port}
            for port in _list(item.get("Ports")) if isinstance(port, dict)
        ]
        summary["Mounts"] = [
            {key: mount[key] for key in ("Type", "Destination", "RW") if key in mount}
            for mount in _list(item.get("Mounts")) if isinstance(mount, dict)
        ]
        inventory.append(summary)
    return inventory


def _sort_containers(containers):
    return sorted(
        containers,
        key=lambda container: (
            container["state"] != "running",
            container["name"].lower(),
        ),
    )


def summarize_inventory(inventory):
    return _sort_containers(map(container_brief, inventory))


def collect_containers(inventory) -> list[dict[str, Any]]:
    workers = min(8, max(1, len(inventory)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        containers = list(pool.map(_container_details_safe, inventory))

    return _sort_containers(containers)


class DockerStatusCache:
    def __init__(self) -> None:
        self._lock = Lock()
        self._created = 0.0
        self._inventory_generation = None
        self._value: dict[str, Any] | None = None

    def get(self, snapshot, force: bool = False) -> dict[str, Any]:
        inventory = snapshot["data"]
        if inventory is None:
            return {
                "containers": [],
                "error": snapshot["error"] or "Docker inventory unavailable",
                "generated_at": int(time.time()),
            }

        with self._lock:
            if (
                not force
                and self._value
                and self._inventory_generation == snapshot["generated_at"]
                and self._value["error"] == snapshot["error"]
                and time.monotonic() - self._created < DOCKER_CACHE_SECONDS
            ):
                return self._value

            self._value = {
                "containers": collect_containers(inventory),
                "error": snapshot["error"],
                "generated_at": int(time.time()),
            }
            self._created = time.monotonic()
            self._inventory_generation = snapshot["generated_at"]
            return self._value


DOCKER_CACHE = DockerStatusCache()
