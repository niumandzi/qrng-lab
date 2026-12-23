"""Cross-check the data used on slides 3 to 6 against the experiment report."""

import json
import unittest
from pathlib import Path

from experiment import summarize


class PresentationDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "docs" / "presentation" / "results.json"
        cls.data = json.loads(path.read_text(encoding="utf-8"))

    def test_control_positions_and_device(self):
        ibm = self.data["ibm"]
        self.assertEqual((ibm["backend"], ibm["qubit"], ibm["job"]),
                         ("ibm_fez", 6, "dcko594f4m3s73cggs2g"))
        for key in ("aer", "ibm"):
            self.assertEqual([len(b) for b in self.data[key]["control"]], [1024] * 3)
        self.assertEqual(self.data["aer"]["control"], ["0" * 1024] * 3)
        positions = [[i for i, b in enumerate(run, 1) if b == "1"] for run in ibm["control"]]
        self.assertEqual(positions, [[], [943], [388, 687]])

    def test_aer_comparison_with_different_seeds(self):
        runs = self.data["aer"]["runs"]
        self.assertEqual(sum(a == b for a, b in zip(runs[0], runs[1], strict=True)), 502)

    def test_totals_and_repeat_conditions(self):
        for name, ones, expected in (
            ("random", [508, 516, 487], 1024),
            ("secrets", [499, 523, 527], 506),
            ("aer", [507, 539, 500], 1024),
            ("ibm", [512, 538, 494], 512),
        ):
            with self.subTest(source=name):
                source = self.data[name]
                runs = source["runs"]
                self.assertEqual([len(run) for run in runs], [1024] * 3)
                self.assertEqual([summarize(run).ones for run in runs], ones)
                if name in ("random", "aer"):
                    self.assertEqual(source["seeds"], [73, 74, 75])
                    other = source["repeat"]
                else:
                    self.assertNotIn("repeat", source)
                    other = runs[1]
                self.assertEqual(sum(a == b for a, b in zip(runs[0], other, strict=True)), expected)
