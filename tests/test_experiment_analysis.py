import unittest

from experiment import summarize


class AnalysisTests(unittest.TestCase):
    def test_known_balance_streak_and_neighbor_correlation(self):
        result = summarize("001110")
        self.assertEqual((result.zeros, result.ones, result.longest_streak), (3, 3, 3))
        self.assertAlmostEqual(result.lag1_correlation, 1 / 6)

    def test_constant_control_has_undefined_correlation(self):
        result = summarize("0" * 32)
        self.assertEqual((result.zeros, result.ones, result.longest_streak), (32, 0, 32))
        self.assertIsNone(result.lag1_correlation)


if __name__ == "__main__":
    unittest.main()
