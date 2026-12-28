"""Unit checks requiring no raw market data or network access."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from correlation_sensitivity import estimate, paired_draws  # noqa: E402


class CorrelationTests(unittest.TestCase):
    def test_matches_independent_loop_with_wrap_and_partial_block(self):
        pairs = np.random.default_rng(41).normal(size=(13, 2))
        ref = np.random.default_rng(17)
        expected = []
        for _ in range(25):
            rows = []
            for _ in range(3):
                start = ref.integers(13)
                rows.extend(pairs[(start + i) % 13] for i in range(5))
            expected.append(np.corrcoef(np.array(rows[:13]).T)[0, 1])
        actual = paired_draws(pairs, 5, 25, np.random.default_rng(17))
        np.testing.assert_allclose(actual, expected, atol=1e-13)

    def test_sign_and_order_of_changes(self):
        x = np.arange(31, dtype=float)
        samples = {"early": np.column_stack((x, -x)), "late": np.column_stack((x, 2*x))}
        result = estimate(samples, 7, 50)
        change = result["changes"]["late"]
        self.assertEqual((change["from"], change["to"]), ("early", "late"))
        self.assertAlmostEqual(change["delta"], 2)
        np.testing.assert_allclose(change["ci"], [2, 2])

    def test_independent_period_draws_and_reproducibility(self):
        x = np.random.default_rng(7).normal(size=(75, 2))
        samples = {"a": x, "b": x.copy()}
        first = estimate(samples, 10, 200)
        self.assertEqual(first, estimate(samples, 10, 200))
        ci = first["changes"]["b"]["ci"]
        self.assertLess(ci[0], 0)
        self.assertGreater(ci[1], 0)

    def test_constant_series_rejected(self):
        with self.assertRaises(ValueError):
            paired_draws(np.ones((20, 2)), 5, 10, np.random.default_rng(3))


if __name__ == "__main__":
    unittest.main()
