import unittest

from execution_receipts.settlement import allocation, rollforward, same_production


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


class StockHistory(unittest.TestCase):
    first = dict(period=2027, opening=0, additions=10, reductions=2, closing=8)
    second = dict(period=2028, opening=8, additions=1, reductions=3, closing=6)

    def test_carry_and_explicit_inherited_balance(self):
        self.assertEqual(rollforward([self.first, self.second]), 6)
        self.assertEqual(rollforward([self.second], opening=8), 6)
        self.assertEqual(rollforward([self.second], opening=8 + 1e-9), 6)

    def test_balanced_rows_can_still_invent_cash(self):
        with self.assertRaisesRegex(ValueError, "opening balance"):
            rollforward([self.first, self.second | {"opening": 9, "closing": 7}])
        with self.assertRaisesRegex(ValueError, "opening balance"):
            rollforward([self.second])
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            rollforward([self.first, self.second | {"closing": 7}])

    def test_dates_and_coverage(self):
        for period in [2026, 2027, 2029, 2028.0, "2028", True]:
            with self.subTest(period=period), self.assertRaises(ValueError):
                rollforward([self.first, self.second | {"period": period}])
        for rows in [[], [None], [{}], [self.first | {"period": True}]]:
            with self.assertRaises(ValueError):
                rollforward(rows)

    def test_all_amounts_checked(self):
        for value in [-1, True, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                rollforward([self.first], opening=value)
            for key in ("opening", "additions", "reductions", "closing"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    rollforward([self.first | {key: value}])
