"""Exécute les unités TNR d'Omphalos contre le backend, horloge figée et réseau mocké.

Usage : python data/tnr/run.py            # résumé par strate
        python data/tnr/run.py --freeze   # régénère references.json (make tnr-refs)
`run_unit` sert aussi aux tests de tests/tnr/.
"""

import dataclasses
import hashlib
import io
import json
import sys
import tempfile
import urllib.error
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend import argos, docker_client, mcps, remote_metrics, server, snapshots  # noqa: E402
from tests import toml_inline  # noqa: E402

HERE = Path(__file__).parent
UNITS = HERE / "units.json"
REFERENCES = HERE / "references.json"
NOW = 1796428800.0  # 2026-12-05T00:00:00Z
CLOCK = SimpleNamespace(time=lambda: NOW, monotonic=lambda: 0.0)


class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromtimestamp(NOW, tz or timezone.utc)


def _plain(value):
    """Convertit dataclasses et tuples en JSON stable."""

    def encode(item):
        return dataclasses.asdict(item) if dataclasses.is_dataclass(item) else list(item)

    return json.loads(json.dumps(value, ensure_ascii=False, sort_keys=True, default=encode))


def _error(exc):
    return {"error": f"{type(exc).__name__}: {exc}"}


def _fastfetch(unit):
    with patch.object(remote_metrics, "time", CLOCK):
        metrics = remote_metrics.normalize_fastfetch(unit["payload"])
    remote_metrics._enrich_nvidia_gpus(metrics, unit["nvidia"].encode())

    return metrics


def _docker(unit):
    def fake_get(path, max_bytes=0):
        if "/logs?" in path:
            return unit["logs"].encode("latin-1")
        return json.dumps(unit["inspect"]).encode()

    with patch.object(docker_client, "_get", fake_get), patch.object(docker_client, "datetime", FrozenDatetime):
        details = docker_client._container_details_safe(unit["summary"])

    return {"brief": docker_client.container_brief(unit["summary"]), "details": details}


class _Context:
    """Réponse factice utilisable dans un `with`."""

    def __init__(self, reply):
        self.reply = reply

    def __enter__(self):
        return self.reply

    def __exit__(self, *exc):
        return False


def _mcp(unit):
    response = unit["response"]

    def fake_urlopen(request, timeout=0):
        if "error" in response:
            raise urllib.error.URLError(response["error"])
        body = response["raw"].encode() if "raw" in response else json.dumps(response["body"]).encode()
        if response["status"] >= 400:
            raise urllib.error.HTTPError(request.full_url, response["status"], "error", {}, io.BytesIO(body))
        return _Context(SimpleNamespace(status=response["status"], read=io.BytesIO(body).read))

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "mcps.toml"
        path.write_text(toml_inline.dumps({"mcps": [unit["config"]]}), encoding="utf-8")
        loaded = mcps.load_mcps(path)
    if not loaded:
        return {"loaded": []}

    with patch.object(mcps, "time", CLOCK), patch.object(mcps.urllib.request, "urlopen", fake_urlopen):
        result = mcps.probe(loaded[0])

    return {"loaded": loaded, "probe": result}


def _argos(unit):
    def fake_fetch(base, path):
        if "error" in unit:
            raise urllib.error.URLError(unit["error"])
        return unit["history"] if "/runs" in path else unit["progress"]

    result = {}
    with patch.object(argos, "_fetch", fake_fetch):
        for name, collect in (("progress", argos.collect_progress), ("history", argos.collect_history)):
            try:
                result[name] = collect("http://argos.example.lan", "/api")
            except (ValueError, urllib.error.URLError) as exc:
                result[name] = _error(exc)

    return result


def _config(unit):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "mcps.toml"
        path.write_text(toml_inline.dumps({"mcps": unit["mcps"]}), encoding="utf-8")
        loaded = mcps.load_mcps(path)

    return {
        "services": server._parse_services(unit["services"]),
        "machines": server._parse_machines(unit["machines"]),
        "mcps": loaded,
    }


def _snapshot(unit):
    generated = None if unit["age"] is None else NOW - unit["age"]
    stored = snapshots.Snapshot(unit["data"], generated, NOW, unit["error"])
    store = SimpleNamespace(load=lambda name: stored)
    source = snapshots.SnapshotSource(store, "tnr", None, unit["interval"], unit["budget"])
    with patch.object(snapshots, "time", CLOCK):
        return source.read()


RUNNERS = {
    "fastfetch": _fastfetch,
    "docker": _docker,
    "mcp": _mcp,
    "argos": _argos,
    "config": _config,
    "snapshot": _snapshot,
}


def _gpu_percent_mutation():
    original = remote_metrics._enrich_nvidia_gpus

    def broken(metrics, output):
        original(metrics, output)
        for gpu in metrics["gpus"]:
            if gpu["vendor"].lower() == "nvidia" and gpu["utilization_percent"] is not None:
                gpu["utilization_percent"] = gpu["utilization_percent"] / 10

    return patch.object(remote_metrics, "_enrich_nvidia_gpus", broken)


def _declared_mutation():
    original = mcps.probe

    def broken(server):
        result = original(server)
        if result["status"] == "stopped":
            result["status"] = "down"
        return result

    return patch.object(mcps, "probe", broken)


def _freshness_mutation():
    original = snapshots.SnapshotSource.read

    def broken(self):
        result = original(self)
        if result["generated_at"] is not None:
            result["freshness"] = "fresh"
        return result

    return patch.object(snapshots.SnapshotSource, "read", broken)


# régressions plantées du plan figé (TDD-TNR.md) : jamais appliquées au code livré
MUTATIONS = {
    "gpu_percent": _gpu_percent_mutation,
    "declared_as_down": _declared_mutation,
    "freshness_ignored": _freshness_mutation,
}


def load_units():
    return json.loads(UNITS.read_text(encoding="utf-8"))


def run_unit(unit):
    """Renvoie la sortie normalisée d'une unité, ou l'erreur levée par le backend."""

    try:
        output = RUNNERS[unit["source"]](unit["input"])
    except Exception as exc:  # une exception fait partie du comportement observé
        output = _error(exc)

    return _plain(output)


def digest(output):
    return hashlib.sha256(json.dumps(output, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def main():
    """Affiche le résumé par strate ; --freeze écrit les références gelées."""

    units = load_units()
    outputs = {unit["id"]: run_unit(unit) for unit in units}
    units_by_id = {unit["id"]: unit for unit in units}

    # résumé par strate
    cells = Counter((unit["source"], unit["state"]) for unit in units)
    errors = Counter((unit["source"], unit["state"]) for unit in units if set(outputs[unit["id"]]) == {"error"})
    for cell, count in sorted(cells.items()):
        log_content = f"{cell[0]:10} {cell[1]:11} unités={count} erreurs_backend={errors[cell]}"
        print(log_content)
    print(f"total={len(units)} empreinte_jeu={digest(outputs)[:16]}")

    if "--sensitivity" in sys.argv:
        for name, mutation in MUTATIONS.items():
            with mutation():
                changed = [key for key in outputs if run_unit(units_by_id[key]) != outputs[key]]
            log_content = f"mutation {name}: unités changées={len(changed)} {changed}"
            print(log_content)

    if "--freeze" in sys.argv:
        references = {key: {"sha256": digest(value), "output": value} for key, value in outputs.items()}
        REFERENCES.write_text(json.dumps(references, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"références → {REFERENCES}")


if __name__ == "__main__":
    main()
