#!/usr/bin/env python3
import hmac
import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from backend.remote_metrics import collect_remote


# alias SSH des machines relayées, ex. OMPHALOS_MACHINE_TARGETS=alpha,beta
TARGET_NAMES = [name.strip() for name in os.environ.get("OMPHALOS_MACHINE_TARGETS", "").split(",")]
TARGETS = {name: name for name in TARGET_NAMES if name}
HOST = os.environ.get("OMPHALOS_MACHINE_HOST", "0.0.0.0")
PORT = int(os.environ.get("OMPHALOS_MACHINE_PORT", "8766"))
TOKEN = os.environ.get("OMPHALOS_MACHINE_TOKEN", os.environ.get("OMPHALOS_KIOSK_TOKEN", ""))


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        expected = f"Bearer {TOKEN}"
        provided = self.headers.get("Authorization", "")
        if not TOKEN or not hmac.compare_digest(provided, expected):
            self._json({"error": "unauthorized"}, status=401)
            return

        machine_id = self.path.removeprefix("/metrics/")
        if self.path != f"/metrics/{machine_id}" or machine_id not in TARGETS:
            self._json({"error": "not found"}, status=404)
            return

        try:
            metrics = collect_remote(TARGETS[machine_id])
        except (json.JSONDecodeError, OSError, subprocess.SubprocessError, ValueError) as exc:
            self._json({"error": str(exc)}, status=502)
            return

        self._json(metrics)

    def log_message(self, message, *args):
        log_content = f"{self.address_string()} - {message % args}"
        print(log_content, flush=True)


def main():
    if not TOKEN:
        raise SystemExit("OMPHALOS_MACHINE_TOKEN is required")

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    log_content = f"Machine metrics relay listening on {HOST}:{PORT}"
    print(log_content, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
