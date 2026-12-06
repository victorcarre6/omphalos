"""Latence de GET /api/status contre la référence machine (à la demande : TNR_LATENCE=1)."""

import importlib.util
import json
import os
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "tnr"
SPEC = importlib.util.spec_from_file_location("tnr_latency", DATA / "latency.py")
latency = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(latency)


@unittest.skipUnless(os.environ.get("TNR_LATENCE"), "latence à la demande (TNR_LATENCE=1)")
class LatencyTests(unittest.TestCase):
    def test_status_latency_within_machine_reference(self):
        """Un dépassement n'est retenu qu'après une seconde série ; le contrôle alterné fait foi."""

        if not latency.REFERENCE.exists():
            self.skipTest("référence absente : python data/tnr/latency.py --alternate --baseline <arbre figé> --save")
        reference = json.loads(latency.REFERENCE.read_text(encoding="utf-8"))
        limit = reference["baseline_ms"] + reference["tolerance_ms"]

        # première série, puis confirmation si dépassement
        first = latency._child(latency.CURRENT, reference["n"])
        if first <= limit:
            return
        second = latency._child(latency.CURRENT, reference["n"])
        self.assertLessEqual(second, limit, f"latence {first:.3f} puis {second:.3f} ms > {limit:.3f} ms")


if __name__ == "__main__":
    unittest.main()
