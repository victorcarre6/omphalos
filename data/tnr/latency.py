"""Latence de GET /api/status sur un backend local, source pré-remplie (aucun réseau).

Usage :
  python data/tnr/latency.py --root <arbre> [--n 30]          # médiane en ms, sur une ligne
  python data/tnr/latency.py --alternate --baseline <arbre figé> [--rounds 6] [--save]
Le contrôle alterné lance tour à tour l'arbre figé et l'arbre courant, chacun dans son
propre processus. --save écrit la référence machine data/tnr/latency.local.json (ignorée par git).
"""

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CURRENT = HERE.parents[1]
REFERENCE = HERE / "latency.local.json"
N_DEFAULT = 30


def median_ms(root, n):
    """Démarre le serveur de `root` sur 127.0.0.1 et renvoie la médiane de n GET /api/status."""

    sys.path.insert(0, str(root))
    from backend import server, snapshots

    # instantané fictif pré-enregistré, lu sans collecte
    with tempfile.TemporaryDirectory() as folder:
        store = snapshots.SnapshotStore(Path(folder) / "snapshots.sqlite3")
        data = {"services": [{"id": "app", "name": "App", "url": "http://app.example.lan/", "status": "up"}], "system": {"hostname": "box.example.lan"}}
        store.save("status", snapshots.Snapshot(data, time.time(), time.time(), None))
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.snapshots = {"status": snapshots.SnapshotSource(store, "status", None, 3600, 60)}
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{httpd.server_address[1]}/api/status"

        # un appel de chauffe, puis n mesures
        urllib.request.urlopen(url).read()
        durations = []
        for _ in range(n):
            started = time.perf_counter()
            urllib.request.urlopen(url).read()
            durations.append((time.perf_counter() - started) * 1000)
        httpd.shutdown()

    return statistics.median(durations)


def _child(root, n):
    command = [sys.executable, __file__, "--root", str(root), "--n", str(n)]
    output = subprocess.run(command, capture_output=True, text=True, check=True).stdout

    return float(output.strip().splitlines()[-1])  # le Handler journalise chaque requête sur stdout


def alternate(baseline, rounds, n):
    """Alterne arbre figé et arbre courant ; renvoie les médianes de chaque côté."""

    sides = {"baseline": [], "current": []}
    for _ in range(rounds):
        sides["baseline"].append(_child(baseline, n))
        sides["current"].append(_child(CURRENT, n))

    return sides


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root")
    parser.add_argument("--n", type=int, default=N_DEFAULT)
    parser.add_argument("--alternate", action="store_true")
    parser.add_argument("--baseline")
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    if args.root:
        print(f"{median_ms(args.root, args.n):.3f}")
        return

    sides = alternate(Path(args.baseline).resolve(), args.rounds, args.n)
    baseline = statistics.median(sides["baseline"])
    current = statistics.median(sides["current"])
    noise = max(sides["baseline"]) - min(sides["baseline"])  # étendue des médianes de l'arbre figé
    result = {
        "baseline_ms": round(baseline, 3),
        "current_ms": round(current, 3),
        "noise_ms": round(noise, 3),
        "tolerance_ms": round(2 * noise, 3),
        "rounds": args.rounds,
        "n": args.n,
        "series": {key: [round(value, 3) for value in values] for key, values in sides.items()},
    }
    print(json.dumps(result, indent=1))

    if args.save:
        REFERENCE.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
