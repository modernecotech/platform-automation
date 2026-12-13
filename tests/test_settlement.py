import unittest

from execution_receipts.settlement import allocation, same_production


class Settlement(unittest.TestCase):
    def test_no_second_distribution(self):
        cash = {"received": 14, "opening": 6}
        self.assertEqual(allocation(cash, {"close": 13, "paid": 7}), 20)
        for value in [8, -1, True, float("nan")]:
            with self.assertRaises(ValueError):
                allocation(cash, {"close": 13, "paid": value})

    def test_only_identical_physical_paths(self):
        a = {"year": 2044, "service": 10, "share": 0}
        same_production([a], [a | {"share": 1}], ["service"])
        for changed in [[], [a | {"year": 2045}], [a | {"service": 9}]]:
            with self.assertRaises(ValueError):
                same_production([a], changed, ["service"])
