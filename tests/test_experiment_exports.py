import csv
from io import StringIO
import unittest

from experiment import Run, export_csv, export_txt


class ExportTests(unittest.TestCase):
    def test_exports_preserve_each_bit_and_provenance(self):
        runs = [
            Run("random", 1, "010", "2026-10-22T10:00:00+00:00", 1.25,
                "raw bits", "Python random", 73),
            Run("aer", 2, "11", "2026-10-22T10:00:01+00:00", 2.5,
                "H + measurement", "Qiskit AerSimulator", None),
        ]
        text = export_txt(runs)
        self.assertIn("source=random run=1 n=3 mode=raw bits seed=73", text)
        self.assertIn("source=aer run=2 n=2 mode=H + measurement seed=N/A", text)
        self.assertEqual([line for line in text.splitlines() if not line.startswith("#") and line], ["010", "11"])

        rows = list(csv.DictReader(StringIO(export_csv(runs))))
        self.assertEqual([(row["source"], row["run"], row["shot"], row["bit"])
                          for row in rows], [
            ("random", "1", "1", "0"), ("random", "1", "2", "1"),
            ("random", "1", "3", "0"), ("aer", "2", "1", "1"),
            ("aer", "2", "2", "1"),
        ])
        self.assertEqual((rows[0]["seed"], rows[3]["seed"]), ("73", ""))
        self.assertEqual(rows[3]["mode"], "H + measurement")
        self.assertEqual(rows[3]["engine"], "Qiskit AerSimulator")
        self.assertEqual(rows[3]["created_utc"], "2026-10-22T10:00:01+00:00")


if __name__ == "__main__":
    unittest.main()
