from __future__ import annotations

import json
import urllib.request


ARGOS_TIMEOUT = 2.5
ARGOS_MAX_BYTES = 2 * 1024 * 1024
RUN_LIMIT = 50
ARGOS_PREFIXES = {"ia": "/api", "cyber": "/api/cyber"}


def _fetch(base, path):
    request = urllib.request.Request(
        f"{base}{path}",
        headers={"Accept": "application/json", "User-Agent": "Omphalos/1.0"},
    )
    with urllib.request.urlopen(request, timeout=ARGOS_TIMEOUT) as response:
        body = response.read(ARGOS_MAX_BYTES + 1)
    if len(body) > ARGOS_MAX_BYTES:
        raise ValueError("Argos response exceeds 2 MiB")
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("Invalid Argos response")
    return payload


def _fields(value, types):
    if not isinstance(value, dict):
        raise ValueError("Invalid Argos object")
    fields = {key: value.get(key) for key in types}
    for key, expected in types.items():
        field = fields[key]
        allowed = expected if isinstance(expected, tuple) else (expected,)
        if field is not None and type(field) not in allowed:
            raise ValueError(f"Invalid Argos field: {key}")
    return fields


def collect_progress(base, prefix):
    payload = _fetch(base, f"{prefix}/refresh")
    if type(payload.get("running")) is not bool:
        raise ValueError("Invalid Argos running state")
    state = _fields(payload, {
        "running": bool,
        "started_at": str,
        "finished_at": str,
        "result": dict,
        "error": str,
    })
    progress = payload.get("progress")
    state["progress"] = None
    if progress is not None:
        state["progress"] = _fields(progress, {
            "stage": str,
            "label": str,
            "percent": (int, float),
            "completed": int,
            "total": int,
            "failed": int,
        })
    return state


def collect_history(base, prefix):
    payload = _fetch(base, f"{prefix}/collection/runs?limit={RUN_LIMIT}")
    runs = payload.get("runs")
    if not isinstance(runs, list) or len(runs) > RUN_LIMIT:
        raise ValueError("Invalid Argos run list")
    history = []
    for run in runs:
        record = _fields(run, {
            "id": int,
            "trigger": str,
            "started_at": str,
            "finished_at": str,
            "status": str,
            "result": dict,
            "error": str,
        })
        if record["id"] is None or not record["status"]:
            raise ValueError("Invalid Argos run identity")
        history.append(record)
    return {"runs": history}
