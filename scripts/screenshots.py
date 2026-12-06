"""Captures des 5 vues, en sombre et en clair, sur le vrai backend nourri de fixtures (aucun réseau).

Usage : make screenshots PLAYWRIGHT_PYTHON=<python du venv Playwright>
Prérequis : dist/ construit (npm run build) et Chromium installé dans le venv Playwright.
Les catalogues viennent de config/*.example.toml ; seuls les accès externes sont simulés :
sondes HTTP, relais de métriques, API Docker, kiosk et mesures de l'hôte.
"""

import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"

# configuration lue à l'import du backend
os.environ.update({
    "OMPHALOS_CONFIG": str(ROOT / "config/services.example.toml"),
    "OMPHALOS_MACHINES_CONFIG": str(ROOT / "config/machines.example.toml"),
    "OMPHALOS_MCPS_CONFIG": str(ROOT / "config/mcps.example.toml"),
    "OMPHALOS_STATIC": str(ROOT / "dist"),
    "OMPHALOS_DOCKER_API_URL": "http://docker.example.lan",
    "OMPHALOS_KIOSK_URL": "http://kiosk.example.lan",
    "OMPHALOS_KIOSK_TOKEN": "fixture",
    "OMPHALOS_MACHINE_TOKEN": "fixture",
})
sys.path.insert(0, str(ROOT))

from backend import docker_client, server, snapshots  # noqa: E402

VIEWS = {
    "home": "Accueil",
    "containers": "Conteneurs",
    "mcps": "Serveurs MCPs",
    "machines": "Machines",
    "health": "Santé",
}
GIB = 1024 ** 3
HOST = {
    "hostname": "server",
    "os": "Debian GNU/Linux 13",
    "model": "Mini PC",
    "kernel": "6.12.0",
    "cpu_model": "8-core CPU",
    "cpu_temperature": 48.0,
    "cpu_count": 8,
    "load_1m": 0.42,
    "load_5m": 0.37,
    "load_15m": 0.31,
    "memory_total": 32 * GIB,
    "memory_used": 11 * GIB,
    "swap_total": 4 * GIB,
    "swap_used": GIB // 4,
    "filesystems": [{"mount": "/", "total": 512 * GIB, "used": 187 * GIB, "filesystem": "ext4"}],
    "power": None,
    "uptime_seconds": 9 * 86400 + 4 * 3600,
}
WORKSTATION = {
    **HOST,
    "hostname": "workstation",
    "os": "Arch Linux",
    "model": "Tower",
    "cpu_model": "16-core CPU",
    "cpu_count": 16,
    "load_1m": 2.1,
    "memory_total": 64 * GIB,
    "memory_used": 23 * GIB,
    "uptime_seconds": 3 * 3600,
}
NAS_USAGE = SimpleNamespace(total=8 * 1024 * GIB, used=5 * 1024 * GIB, free=3 * 1024 * GIB)
STARTED = "2026-12-01T08:00:00Z"
CONTAINERS = [
    ("a1", "omphalos", "omphalos:latest", "running", "healthy", [{"PrivatePort": 8080, "PublicPort": 3141, "Type": "tcp"}]),
    ("b2", "omphalos-docker-proxy", "docker-socket-proxy:v0.4.2", "running", "none", []),
    ("c3", "wiki", "wiki:2.5", "running", "healthy", [{"PrivatePort": 3000, "PublicPort": 8080, "Type": "tcp"}]),
    ("d4", "notebook", "notebook:7", "exited", "none", []),
]
RESPONSES = {
    "http://wiki.example.lan:8080/health": (200, {"status": "ok"}),
    "http://192.0.2.10:8888": (503, {"status": "starting"}),
    "http://search.example.lan:8765/health": (200, {"status": "ok", "index": True, "cache": False, "documents": 1284}),
    "http://host.docker.internal:8766/metrics/workstation": (200, server._local_agent_metrics(WORKSTATION)),
    "http://kiosk.example.lan/status": (200, {"view": "live"}),
    "http://crawler.example.lan:3002/recherche/api/health": (200, {"status": "ok"}),
    "http://192.0.2.10:1207/api/health": (200, {"status": "ok"}),
    "http://192.0.2.20:1111/health": (200, {"status": "ok"}),
    "http://192.0.2.20:8889": (200, {"status": "ok"}),
    "http://192.0.2.10:1337": (200, {"status": "ok"}),
    # LLM local éteint : dépendance optionnelle perdue, serveur dégradé
    "http://crawler.example.lan:3002/mcp/health": (
        200,
        {"status": "ok", "searxng": True, "firecrawl": True, "ollama": False, "model": "qwen3:8b"},
    ),
    "http://192.0.2.10:1207/mcp/health": (200, {"status": "ok", "index": True, "articles": 4821, "feeds": 63}),
}


class Response:
    def __init__(self, status, payload):
        self.status = status
        self._body = json.dumps(payload).encode()

    def read(self, size=-1):
        return self._body if size < 0 else self._body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(request, timeout=None):
    """Répond aux URL connues ; toute autre adresse est injoignable."""

    url = request.full_url if isinstance(request, urllib.request.Request) else request
    if url not in RESPONSES:
        raise urllib.error.URLError("connection refused")
    status, payload = RESPONSES[url]
    if status >= 400:
        raise urllib.error.HTTPError(url, status, "error", {}, None)

    return Response(status, payload)


def fake_docker(path, max_bytes=0):
    """API Docker en lecture : liste, inspection et journaux des conteneurs fictifs."""

    # liste
    if path.startswith("/containers/json"):
        summaries = [
            {
                "Id": cid,
                "Names": [f"/{name}"],
                "Image": image,
                "State": state,
                "Status": "Up 4 days" if state == "running" else "Exited (0) 2 hours ago",
                "Ports": ports,
                "Mounts": [{"Type": "volume", "Destination": "/data", "RW": True}],
            }
            for cid, name, image, state, _, ports in CONTAINERS
        ]
        return json.dumps(summaries).encode()

    # journaux puis inspection
    cid = path.split("/")[2]
    if path.endswith("/json"):
        state, health = next((c[3], c[4]) for c in CONTAINERS if c[0] == cid)
        inspect = {
            "State": {"Status": state, "Running": state == "running", "StartedAt": STARTED, "ExitCode": 0, "Health": {"Status": health}},
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}, "Memory": 512 * 1024 ** 2, "NanoCpus": 1_000_000_000},
            "NetworkSettings": {"Networks": {"default": {}}},
            "RestartCount": 0,
        }
        return json.dumps(inspect).encode()

    return b"2026-12-01T08:00:01Z service started\n2026-12-01T08:00:02Z listening on :8080\n"


def fake_read(path):
    return "/dev/sdb1 /srv/nas ext4 rw 0 0" if str(path).endswith("1/mounts") else ""


def serve(folder):
    """Démarre le serveur HTTP du backend sur 127.0.0.1 avec des instantanés pré-collectés."""

    # instantanés status et docker, collectés une fois sur les fixtures
    store = snapshots.SnapshotStore(Path(folder) / "snapshots.sqlite3")
    now = time.time()
    store.save("status", snapshots.Snapshot(server.collect_status(), now, now, None))
    store.save("docker", snapshots.Snapshot(docker_client.collect_inventory(), now, now, None))

    # serveur
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    httpd.snapshots = {name: snapshots.SnapshotSource(store, name, None, 3600, 60) for name in ("status", "docker")}
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    return httpd


def capture(base_url):
    """Une capture pleine page par vue et par thème ; renvoie les fichiers écrits."""

    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for theme in ("dark", "light"):
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.add_init_script(f"localStorage.setItem('omphalos-theme', '{theme}')")
            page.goto(base_url, wait_until="networkidle")
            for slug, label in VIEWS.items():
                page.get_by_role("tab", name=label, exact=True).click()
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(400)  # transitions CSS
                target = OUT / f"{slug}-{theme}.png"
                page.screenshot(path=str(target), full_page=True)
                written.append(target.name)
            page.close()
        browser.close()

    return written


def main():
    with (
        tempfile.TemporaryDirectory() as folder,
        patch.object(urllib.request, "urlopen", fake_urlopen),
        patch.object(docker_client, "_get", fake_docker),
        patch.object(server, "host_metrics", lambda: dict(HOST)),
        patch.object(server, "_read", fake_read),
        patch.object(server.shutil, "disk_usage", lambda path: NAS_USAGE),
    ):
        httpd = serve(folder)
        written = capture(f"http://127.0.0.1:{httpd.server_address[1]}/")
        httpd.shutdown()

    # logging
    log_content = "\n".join(sorted(written))
    print(log_content)


if __name__ == "__main__":
    main()
