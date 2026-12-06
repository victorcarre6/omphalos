"""Non-régression qualité : sorties normalisées des unités de data/tnr contre les références gelées."""

import importlib.util
import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "tnr"
SPEC = importlib.util.spec_from_file_location("tnr_run", DATA / "run.py")
run = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run)


class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = run.load_units()
        cls.references = json.loads(run.REFERENCES.read_text(encoding="utf-8"))

    def test_every_unit_has_a_reference(self):
        self.assertEqual({unit["id"] for unit in self.units}, set(self.references))

    def test_outputs_match_frozen_references(self):
        for unit in self.units:
            with self.subTest(unit=unit["id"]):
                output = run.run_unit(unit)
                self.assertEqual(output, self.references[unit["id"]]["output"])

    def test_planted_regressions_are_detected(self):
        """Chaque régression plantée du plan doit changer au moins une sortie de référence."""

        for name, mutation in run.MUTATIONS.items():
            with self.subTest(mutation=name), mutation():
                changed = [
                    unit["id"]
                    for unit in self.units
                    if run.run_unit(unit) != self.references[unit["id"]]["output"]
                ]
                self.assertTrue(changed, f"{name} invisible sur data/tnr")


if __name__ == "__main__":
    unittest.main()
