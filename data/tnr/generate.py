"""Génère le jeu TNR fictif d'Omphalos dans data/tnr/units.json.

Usage : python data/tnr/generate.py
Chaque unité est un payload de source fictif (example.lan, 192.0.2.0/24),
rangé dans une strate source × état. Graine figée : même graine, même jeu.
"""

import json
import random
from pathlib import Path

SEED = 20261204
PER_CELL = 3
OUT = Path(__file__).with_name("units.json")
HOSTS = ["alpha", "bravo", "charlie", "delta", "echo"]


def _ip(rng):
    return f"192.0.2.{rng.randint(10, 250)}"


def _fastfetch(rng, state, index=0):
    """Sortie fastfetch JSON (liste de modules) et lignes nvidia-smi éventuelles."""

    host = rng.choice(HOSTS)
    total = rng.choice([8, 16, 32, 64]) * 1024**3
    used = int(total * rng.uniform(0.1, 0.95))
    disk_total = rng.choice([256, 512, 1024]) * 1024**3
    payload = [
        {"type": "Title", "result": {"hostName": f"{host}.example.lan"}},
        {"type": "OS", "result": {"prettyName": "Example Linux 1.0"}},
        {"type": "Host", "result": {"vendor": "Example", "name": f"Box {rng.randint(1, 9)}", "version": "1"}},
        {"type": "Kernel", "result": {"release": "6.1.0-example", "architecture": "x86_64"}},
        {"type": "Uptime", "result": {"uptime": rng.randint(1, 10**9)}},
        {"type": "CPU", "result": {"cpu": "Example CPU", "cores": {"logical": 8, "physical": 4}, "temperature": rng.randint(30, 90)}},
        {"type": "CPUUsage", "result": [round(rng.uniform(0, 100), 1) for _ in range(4)]},
        {"type": "Loadavg", "result": [round(rng.uniform(0, 8), 2) for _ in range(3)]},
        {"type": "GPU", "result": [{"index": 0, "name": "Example GPU", "vendor": "NVIDIA", "driver": "550.0", "coreUsage": None, "temperature": 50, "memory": {"dedicated": {"total": 8 * 1024**3, "used": 1024**3}}}]},
        {"type": "Memory", "result": {"total": total, "used": used}},
        {"type": "Swap", "result": [{"total": 2 * 1024**3, "used": rng.randint(0, 1024**3)}]},
        {"type": "Disk", "result": [
            {"mountpoint": "/", "mountFrom": "/dev/sda1", "filesystem": "ext4", "volumeType": ["Regular"], "bytes": {"total": disk_total, "used": disk_total // 2, "available": disk_total // 2}},
            {"mountpoint": "/boot", "mountFrom": "/dev/sda0", "filesystem": "vfat", "volumeType": ["Hidden"], "bytes": {"total": 1, "used": 1, "available": 0}},
        ]},
        {"type": "Battery", "result": [{"modelName": "Example Cell", "status": "AC Connected, Charging", "capacity": rng.randint(5, 100)}]},
    ]
    nvidia = f"0, {rng.randint(0, 100)}, 8192, {rng.randint(100, 8000)}\n"

    # variantes par état
    if state == "dégradé":
        payload[9] = {"type": "Memory", "error": "module failed"}
        payload[8]["result"][0]["memory"] = {"shared": {"total": 2 * 1024**3, "used": 1024**3}}
        nvidia = "garbage line\n"
    elif state == "hors ligne":
        payload = []
        nvidia = ""
    elif state == "malformé":
        payload[6]["result"] = ["high", None, 42]
        payload[8]["result"] = {"not": "a list"}
        payload[11]["result"] = "disk?"
        payload[7]["result"] = [1.5]
        nvidia = "0, x, 1, 2\n0, 1, 2\n"

    return {"payload": payload, "nvidia": nvidia}


def _docker(rng, state, index=0):
    """Résumé de liste Docker, inspect et logs bruts d'un conteneur."""

    name = f"svc-{rng.choice(HOSTS)}-{rng.randint(1, 99)}"
    summary = {
        "Id": "".join(rng.choice("0123456789abcdef") for _ in range(64)),
        "Names": [f"/{name}"],
        "Image": f"example/{name}:1.{rng.randint(0, 9)}",
        "State": "running",
        "Status": "Up 3 hours",
        "Ports": [{"PrivatePort": 8080, "PublicPort": rng.randint(3000, 3999), "Type": "tcp"}, {"PrivatePort": 9090}],
        "Mounts": [{"Type": "volume", "Destination": "/data", "RW": True}, {"Type": "bind", "Destination": "/config", "RW": False}],
    }
    inspect = {
        "State": {"Status": "running", "Running": True, "StartedAt": "2026-12-01T08:00:00.123456789Z", "ExitCode": 0, "OOMKilled": False, "Health": {"Status": "healthy"}},
        "RestartCount": 0,
        "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}, "NanoCpus": 1_500_000_000, "Memory": 512 * 1024**2},
        "NetworkSettings": {"Networks": {"default": {}, "backend": {}}},
    }
    logs = f"2026-12-01T08:00:00Z started on {_ip(rng)}\n"

    # variantes par état
    if state == "dégradé":
        summary["Status"] = "Up 2 minutes (unhealthy)"
        inspect["State"]["Health"] = {"Status": "unhealthy"}
        inspect["RestartCount"] = rng.randint(1, 9)
        logs = "\x1b[31merror\x1b[0m: probe failed\n"
    elif state == "hors ligne":
        summary["State"] = "exited"
        summary["Status"] = "Exited (137) 1 hour ago"
        inspect["State"].update({"Status": "exited", "Running": False, "ExitCode": 137, "OOMKilled": True})
        logs = ""
    elif state == "malformé":
        summary["Names"] = "not-a-list"
        summary["Ports"] = [{"PrivatePort": "8080"}, "junk"]
        summary["Mounts"] = None
        inspect = {"State": "broken", "HostConfig": [], "RestartCount": 2}
        logs = "\x01\x00\x00\x00\x00\x00\x00\x99short"

    return {"summary": summary, "inspect": inspect, "logs": logs}


def _mcp(rng, state, index=0):
    """Entrée de config MCP et réponse de sa sonde."""

    host = rng.choice(HOSTS)
    port = rng.randint(8000, 8999)
    config = {
        "id": f"mcp-{host}",
        "name": f"MCP {host.title()}",
        "purpose": "Serveur MCP fictif.",
        "host": host,
        "state": "deployed",
        "transport": "http",
        "url": f"http://{host}.example.lan:{port}/mcp",
        "health_url": f"http://{host}.example.lan:{port}/health",
        "expect": {"service": "example"},
        "health_keys": [{"key": "index", "label": "Index", "critical": True}, {"key": "cache", "label": "Cache", "critical": False}],
        "facts": [{"key": "documents", "label": "Documents"}],
        "tools": [{"name": "search", "description": "Recherche", "params": [{"name": "q", "type": "string", "required": True}]}],
    }
    response = {"status": 200, "body": {"service": "example", "index": True, "cache": True, "documents": rng.randint(1, 5000)}}

    # variantes par état
    if state == "dégradé":
        response = {"status": 503, "body": {"service": "example", "index": True, "cache": False, "documents": 0}}
    elif state == "hors ligne":
        config["state"] = ["declared", "deployed"][index % 2]  # cellule de chemin
        response = {"error": "connection refused"}
    elif state == "malformé":
        config["tools"] = "not-a-list"
        config["health_keys"] = [{"label": "sans clé"}, 3]
        response = {"status": 200, "raw": "<html>not json</html>"}

    return {"config": config, "response": response}


def _argos(rng, state, index=0):
    """Réponses Argos de progression et d'historique."""

    runs = [
        {"id": index, "trigger": rng.choice(["timer", "manual"]), "started_at": "2026-12-01T06:00:00Z", "finished_at": "2026-12-01T06:05:00Z", "status": "success", "result": {"items": rng.randint(0, 99)}, "error": None}
        for index in range(1, rng.randint(2, 5))
    ]
    progress = {"running": False, "started_at": "2026-12-01T06:00:00Z", "finished_at": "2026-12-01T06:05:00Z", "result": {"items": 12}, "error": None, "progress": None}

    # variantes par état
    if state == "dégradé":
        progress = {"running": True, "started_at": "2026-12-01T06:00:00Z", "progress": {"stage": "fetch", "label": "Collecte", "percent": round(rng.uniform(1, 99), 1), "completed": 3, "total": 9, "failed": 1}}
        runs[-1].update({"status": "failed", "error": "timeout"})
    elif state == "hors ligne":
        return {"error": "connection refused"}
    elif state == "malformé":
        progress = {"running": "yes"}
        runs = [{"id": "one", "status": ""}]

    return {"progress": progress, "history": {"runs": runs}}


def _config(rng, state, index=0):
    """Catalogues services, machines et MCPs sous forme de données."""

    host = rng.choice(HOSTS)
    services = [
        {"id": f"app-{host}", "name": f"App {host.title()}", "role": "Exemple", "category": "Outils", "url": f"http://{host}.example.lan:{rng.randint(3000, 3999)}/", "favicon_url": "/service-icons/example.svg"},
        {"name": "Docs", "url": f"http://{_ip(rng)}:8080/"},
    ]
    machines = [
        {"id": "local", "name": "Local", "address": _ip(rng), "source": "local"},
        {"id": host, "name": host.title(), "address": f"{host}.example.lan", "source": "relay", "metrics_url": f"http://{host}.example.lan:8766/metrics"},
        {"id": "nas", "name": "NAS", "address": _ip(rng), "source": "mount", "mount_path": "/srv/nas"},
    ]
    mcps = [_mcp(rng, "ok")["config"]]

    # variantes par état
    if state == "dégradé":
        services.append({"name": "Sans URL"})
        services.append(dict(services[0]))
        machines.append({"id": "x", "name": "X", "address": "x.example.lan", "source": "relay"})
        mcps.append({"name": "Sans sonde", "transport": "http"})
    elif state == "malformé":
        services = ["junk", {"name": 3, "url": "ftp://example.lan/"}, None]
        machines = [{"id": "m", "name": "M", "address": "m", "source": "mount", "mount_path": "relative"}, 7]
        mcps = [{"name": "Bad", "transport": "carrier-pigeon", "health_url": "http://example.lan/h"}, "junk"]

    return {"services": services, "machines": machines, "mcps": mcps}


def _snapshot(rng, state, index=0):
    """Instantané stocké et âge relatif à l'horloge figée."""

    data = {"value": rng.randint(0, 100)}
    interval, budget = 30, 10

    # variantes par état
    if state == "ok":
        return {"data": data, "age": rng.randint(0, interval), "error": None, "interval": interval, "budget": budget}
    if state == "dégradé":
        stale_by_age = index % 2 == 0  # cellule de chemin
        return {"data": data, "age": interval + budget + rng.randint(1, 600) if stale_by_age else 5, "error": None if stale_by_age else "collect failed", "interval": interval, "budget": budget}
    return {"data": None, "age": None, "error": "never collected", "interval": interval, "budget": budget}


SOURCES = {
    "fastfetch": _fastfetch,
    "docker": _docker,
    "mcp": _mcp,
    "argos": _argos,
    "config": _config,
    "snapshot": _snapshot,
}
STATES = ["ok", "dégradé", "hors ligne", "malformé"]
NOT_APPLICABLE = {("config", "hors ligne"), ("snapshot", "malformé")}
PATH_CELLS = {("mcp", "hors ligne"), ("snapshot", "dégradé")}  # 2 branches × 2 unités


def main():
    """Écrit units.json : PER_CELL unités par cellule applicable."""

    rng = random.Random(SEED)

    # une unité par tirage dans chaque cellule applicable
    units = []
    for source, build in SOURCES.items():
        for state in STATES:
            if (source, state) in NOT_APPLICABLE:
                continue
            count = 4 if (source, state) in PATH_CELLS else PER_CELL
            for index in range(count):
                unit = {
                    "id": f"{source}-{STATES.index(state)}-{index}",
                    "source": source,
                    "state": state,
                    "input": build(rng, state, index),
                }
                units.append(unit)

    OUT.write_text(json.dumps(units, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(units)} unités → {OUT}")


if __name__ == "__main__":
    main()
