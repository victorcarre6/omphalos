from __future__ import annotations

import concurrent.futures
import json
import os
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("OMPHALOS_MCPS_CONFIG", ROOT / "config/mcps.local.toml"))
PROBE_TIMEOUT = float(os.environ.get("OMPHALOS_PROBE_TIMEOUT", "2.5"))
CACHE_SECONDS = float(os.environ.get("OMPHALOS_MCPS_CACHE_SECONDS", "10"))
MAX_HEALTH_BYTES = 16 * 1024
STATES = {"deployed", "declared"}
TRANSPORTS = {"http", "stdio"}


@dataclass(frozen=True)
class Dependency:
    key: str
    label: str
    critical: bool


@dataclass(frozen=True)
class Fact:
    key: str
    label: str


@dataclass(frozen=True)
class Param:
    name: str
    type: str
    required: bool
    default: str
    description: str


@dataclass(frozen=True)
class Tool:
    name: str
    summary: str
    detail: str
    duration: str
    params: tuple[Param, ...]


@dataclass(frozen=True)
class Resource:
    scheme: str
    count: int
    summary: str


@dataclass(frozen=True)
class Mcp:
    id: str
    name: str
    purpose: str
    detail: str
    host: str
    state: str
    transport: str
    url: str
    health_url: str
    repository: str
    service_url: str
    service_label: str
    expect: dict[str, Any]
    health_keys: tuple[Dependency, ...]
    facts: tuple[Fact, ...]
    tools: tuple[Tool, ...]
    resources: tuple[Resource, ...]
    notes: tuple[str, ...] = field(default=())


def _text(value: Any, default: str = "") -> str:
    return value.strip() if isinstance(value, str) and value.strip() else default


def _http_url(value: Any) -> str:
    text = _text(value)
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        return ""
    return text if parsed.scheme in {"http", "https"} and parsed.netloc else ""


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _scalar(value: Any) -> str:
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return _text(value)


def _parse_params(value: Any) -> tuple[Param, ...]:
    params: list[Param] = []
    for raw in _list(value):
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name"))
        if not name:
            continue
        params.append(
            Param(
                name=name,
                type=_text(raw.get("type"), "string"),
                required=raw.get("required") is True,
                default=_text(raw.get("default")),
                description=_text(raw.get("description")),
            )
        )
    return tuple(params)


def _parse_tools(value: Any) -> tuple[Tool, ...]:
    tools: list[Tool] = []
    seen: set[str] = set()
    for raw in _list(value):
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name"))
        if not name or name in seen:
            continue
        seen.add(name)
        tools.append(
            Tool(
                name=name,
                summary=_text(raw.get("summary")),
                detail=_text(raw.get("detail")),
                duration=_text(raw.get("duration")),
                params=_parse_params(raw.get("params")),
            )
        )
    return tuple(tools)


def _parse_resources(value: Any) -> tuple[Resource, ...]:
    resources: list[Resource] = []
    for raw in _list(value):
        if not isinstance(raw, dict):
            continue
        scheme = _text(raw.get("scheme"))
        if not scheme:
            continue
        count = raw.get("count")
        resources.append(
            Resource(
                scheme=scheme,
                count=count if isinstance(count, int) and count >= 0 else 0,
                summary=_text(raw.get("summary")),
            )
        )
    return tuple(resources)


def _parse_dependencies(value: Any) -> tuple[Dependency, ...]:
    dependencies: list[Dependency] = []
    for raw in _list(value):
        if not isinstance(raw, dict):
            continue
        key = _text(raw.get("key"))
        if not key:
            continue
        dependencies.append(
            Dependency(
                key=key,
                label=_text(raw.get("label"), key),
                critical=raw.get("critical") is not False,
            )
        )
    return tuple(dependencies)


def _parse_facts(value: Any) -> tuple[Fact, ...]:
    facts: list[Fact] = []
    for raw in _list(value):
        if not isinstance(raw, dict):
            continue
        key = _text(raw.get("key"))
        if key:
            facts.append(Fact(key=key, label=_text(raw.get("label"), key)))
    return tuple(facts)


def load_mcps(path: Path = CONFIG_PATH) -> list[Mcp]:
    try:
        payload = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # TOMLDecodeError et UnicodeDecodeError sont des ValueError
        return []
    items = payload.get("mcps", [])
    result: list[Mcp] = []
    seen: set[str] = set()
    for raw in items if isinstance(items, list) else []:
        if not isinstance(raw, dict):
            continue
        name = _text(raw.get("name"))
        server_id = _text(raw.get("id"), name.lower().replace(" ", "-"))
        health_url = _http_url(raw.get("health_url"))
        transport = _text(raw.get("transport"), "http")
        if not name or not server_id or server_id in seen:
            continue
        if transport not in TRANSPORTS:
            continue
        # Une entrée sans sonde ne pourrait afficher qu'une pastille inventée.
        if transport == "http" and not health_url:
            continue
        expect = raw.get("expect")
        seen.add(server_id)
        result.append(
            Mcp(
                id=server_id,
                name=name,
                purpose=_text(raw.get("purpose")),
                detail=_text(raw.get("detail")),
                host=_text(raw.get("host")),
                state=_text(raw.get("state"), "deployed")
                if _text(raw.get("state"), "deployed") in STATES
                else "deployed",
                transport=transport,
                url=_http_url(raw.get("url")),
                health_url=health_url,
                repository=_text(raw.get("repository")),
                service_url=_http_url(raw.get("service_url")),
                service_label=_text(raw.get("service_label"), "Interface associée"),
                expect=expect if isinstance(expect, dict) else {},
                health_keys=_parse_dependencies(raw.get("health_keys")),
                facts=_parse_facts(raw.get("facts")),
                tools=_parse_tools(raw.get("tools")),
                resources=_parse_resources(raw.get("resources")),
                notes=tuple(
                    note for note in _list(raw.get("notes")) if _text(note)
                ),
            )
        )
    return result


def _health_payload(response: Any) -> dict[str, Any] | None:
    try:
        body = response.read(MAX_HEALTH_BYTES + 1)
    except OSError:
        return None
    if len(body) > MAX_HEALTH_BYTES:
        return None
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _verdict(server: Mcp, payload: dict[str, Any] | None, status_code: int) -> str:
    """Traduit une sonde en pastille. Une clé critique fausse prime sur le code HTTP."""

    if payload is None:
        if status_code < 400:
            return "healthy"
        return "degraded" if status_code < 500 else "down"

    for key, expected in server.expect.items():
        if payload.get(key) != expected:
            return "down"

    degraded = False
    for dependency in server.health_keys:
        if payload.get(dependency.key) is not True:
            if dependency.critical:
                return "down"
            degraded = True

    if degraded:
        return "degraded"
    return "healthy" if status_code < 400 else "degraded"


def probe(server: Mcp) -> dict[str, Any]:
    started = time.monotonic()
    checked_at = int(time.time())

    # Un serveur stdio n'écoute sur aucun port : rien à sonder sur lui-même.
    if server.transport == "stdio":
        return {
            "status": "unknown",
            "status_code": None,
            "latency_ms": 0,
            "checked_at": checked_at,
            "error": None,
            "dependencies": [],
            "facts": [],
        }

    request = urllib.request.Request(
        server.health_url,
        method="GET",
        headers={"User-Agent": "Omphalos/1.0", "Accept": "application/json"},
    )
    payload: dict[str, Any] | None = None
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT) as response:
            status_code = response.status
            payload = _health_payload(response)
        error = None
    except urllib.error.HTTPError as exc:
        # Une sonde dégradée répond souvent 503 avec le détail dans le corps.
        status_code = exc.code
        payload = _health_payload(exc)
        error = f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        status_code = None
        error = str(getattr(exc, "reason", exc))

    if status_code is None:
        status = "stopped" if server.state == "declared" else "down"
    else:
        status = _verdict(server, payload, status_code)
        if status != "down":
            error = None

    return {
        "status": status,
        "status_code": status_code,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "checked_at": checked_at,
        "error": error,
        "dependencies": [
            {
                "key": dependency.key,
                "label": dependency.label,
                "critical": dependency.critical,
                "ok": bool(payload and payload.get(dependency.key) is True),
            }
            for dependency in server.health_keys
        ],
        "facts": [
            {"key": fact.key, "label": fact.label, "value": value}
            for fact in server.facts
            if (value := _scalar((payload or {}).get(fact.key)))
        ],
    }


class McpStatusCache:
    def __init__(self) -> None:
        self._lock = Lock()
        self._created = 0.0
        self._value: dict[str, Any] | None = None

    def get(self, force: bool = False) -> dict[str, Any]:
        with self._lock:
            if (
                not force
                and self._value
                and time.monotonic() - self._created < CACHE_SECONDS
            ):
                return self._value

            servers = load_mcps()
            if servers:
                workers = min(8, len(servers))
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    checks = list(pool.map(probe, servers))
            else:
                checks = []

            self._value = {
                "servers": [
                    {**asdict(server), "check": check}
                    for server, check in zip(servers, checks)
                ],
                "error": None if servers else "Aucun serveur MCP catalogué.",
                "generated_at": int(time.time()),
            }
            self._created = time.monotonic()
            return self._value


MCP_CACHE = McpStatusCache()
