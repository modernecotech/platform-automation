import unittest

from execution_receipts.ensemble import batches, frontier, paired


class MatchedExperiments(unittest.TestCase):
    def test_matching(self):
        a = dict(design=1, future="dry", status="ok", cash=120)
        b = dict(design=1, future="wet", status="failed", error="invalid input")
        axes = ([1], ["dry", "wet"], ["cash"])
        self.assertEqual(paired([a, b], *axes), {(1, "wet"): "invalid input"})
        for rows in (
            [a, a],
            [a],
            [a, b | {"error": ""}],
            [b, a | {"cash": float("inf")}],
        ):
            with self.assertRaises(ValueError):
                paired(rows, *axes)

    def test_pareto(self):
        self.assertEqual(
            frontier(dict(a=(1, 2), b=(2, 1), c=(1, 1), d=(1, 2))), {"a", "b", "d"}
        )
        self.assertEqual(frontier(dict(a=(0,), b=(0,), c=(1,))), {"c"})

    def test_order(self):
        for jobs in (1, 2):
            self.assertEqual(list(batches(abs, [-3, 1], jobs)), [3, 1])
