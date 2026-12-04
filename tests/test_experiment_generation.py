import unittest
from unittest.mock import patch

from experiment import MAX_BASE_SEED, generate_bits, generate_comparison


class GenerationTests(unittest.TestCase):
    def test_seeded_random_is_reproducible(self):
        first = generate_bits("random", 64, 73)
        self.assertEqual(first, generate_bits("random", 64, 73))
        self.assertEqual(len(first), 64)
        self.assertTrue(set(first) <= {"0", "1"})

    def test_secrets_returns_unseeded_binary_bits(self):
        bits = generate_bits("secrets", 64, None)
        self.assertEqual(len(bits), 64)
        self.assertTrue(set(bits) <= {"0", "1"})
        with self.assertRaises(ValueError):
            generate_bits("secrets", 64, 73)

    def test_aer_control_without_h_is_all_zeros(self):
        self.assertEqual(generate_bits("aer", 64, 73, hadamard=False), "0" * 64)

    def test_aer_seed_repeats_ordered_shots(self):
        first = generate_bits("aer", 128, 73)
        self.assertEqual(first, generate_bits("aer", 128, 73))
        self.assertEqual(len(first), 128)
        self.assertTrue(set(first) <= {"0", "1"})

    def test_comparison_records_distinct_seed_per_repeat(self):
        runs = generate_comparison(32, 3, hadamard=False, base_seed=73)
        self.assertEqual(len(runs), 9)
        for source in ("random", "secrets", "aer"):
            source_runs = [run for run in runs if run.source == source]
            self.assertEqual([run.number for run in source_runs], [1, 2, 3])
            self.assertTrue(all(len(run.bits) == 32 for run in source_runs))
            self.assertEqual(
                [run.seed for run in source_runs],
                [None, None, None] if source == "secrets" else [73, 74, 75],
            )
        self.assertTrue(all(run.bits == "0" * 32 for run in runs if run.source == "aer"))

    def test_automatic_random_base_seed_can_be_reused(self):
        with patch("experiment.secrets.randbelow", return_value=MAX_BASE_SEED) as choose_seed:
            automatic = generate_comparison(32, 2, hadamard=False)
        choose_seed.assert_called_once_with(MAX_BASE_SEED + 1)
        repeated = generate_comparison(32, 2, hadamard=False, base_seed=automatic[0].seed)
        self.assertEqual(automatic[0].seed, MAX_BASE_SEED)
        self.assertEqual([run.bits for run in automatic[:2]], [run.bits for run in repeated[:2]])


if __name__ == "__main__":
    unittest.main()
