"""Synthetic policy, liquidity and payment checks without a sibling checkout."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from execution_receipts import services as s

RULE = {"cap": 0.4, "cover": 0.5, "brake": True, "jobs_m": 35}


class ServiceOrders(unittest.TestCase):
    def test_rule_ranges_and_types(self):
        self.assertEqual(s.rule_from({"service_rule": RULE}), RULE)
        for key, value in (
            ("brake", 1),
            ("cover", 1.1),
            ("cap", -1),
            ("cap", 0.41),
            ("cover", True),
            ("jobs_m", 76),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                s.rule_from({"service_rule": RULE | {key: value}})

    def test_population_growth_rail_and_annual_brake(self):
        rail = 100
        ordinary = 22_153.846153846152 / 12 - 1000 / 12 - rail
        for oil, december, brake in ((8250, 0, False), (8250, 0.1, True), (8249, 0, True)):
            plan = s.orders(RULE, 1.2 * s.PEOPLE, rail, oil, december, 0)
            self.assertAlmostEqual(plan["ordinary_base_m"], ordinary)
            self.assertAlmostEqual(plan["service_target_m"], s.BASE * 1.2)
            self.assertAlmostEqual(plan["service_order_m"], s.BASE * 0.1)
            self.assertAlmostEqual(plan["cancelled_m"], ordinary * 0.4 if brake else s.BASE * 0.1)
            self.assertAlmostEqual(plan["service_paid_m"], s.BASE * 1.1)

    def test_order_cap_and_service_delay_after_capital_exhaustion(self):
        plan = s.orders(RULE, s.PEOPLE * 3, 0, 8250, 0, 1200)
        limit = plan["ordinary_base_m"] * 0.4
        self.assertEqual(plan["service_order_m"], limit)
        self.assertEqual(plan["cancelled_m"], limit)
        self.assertAlmostEqual(plan["service_gap_m"], 1200 - (plan["ordinary_base_m"] - limit))
        self.assertAlmostEqual(plan["service_paid_m"] + plan["service_gap_m"], s.BASE + limit)
        flat = s.orders(RULE | {"brake": False}, s.PEOPLE * 0.9, 0, 8000, 2, 0)
        self.assertEqual(flat["cancelled_m"], 0)

    def test_household_failure_stops_the_check(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "case.json").write_text(
                '{"service_rule":{"cap":0,"cover":0,"brake":false,"jobs_m":35},"service_import_share":0.16}'
            )
            with patch.object(
                s.households, "verify", side_effect=ValueError("unfunded wallet")
            ) as verify:
                with self.assertRaisesRegex(ValueError, "unfunded wallet"):
                    s.verify(folder)
                verify.assert_called_once_with(folder)


class Financing(unittest.TestCase):
    def setUp(self):
        self.row = {
            "revenue_m": 119_538.46153846153 / 12 - 500,
            "bank_funding_m": 30,
            "bank_loss_m": 10,
            "new_credit_m": 25,
            "repaid_credit_m": 5,
        }
        self.plan = {"cancelled_m": 100, "service_order_m": 100}

    def test_funded_orders_share_the_old_budget_and_only_extra_cuts_release_cash(self):
        base = s.finance(self.row, s.OPENING, self.plan)
        self.assertAlmostEqual(base["financing_m"], 500)
        self.assertAlmostEqual(base["debt_m"], 130000)
        brake = s.finance(self.row, s.OPENING, self.plan | {"cancelled_m": 200})
        self.assertAlmostEqual(brake["financing_m"], 400)
        self.assertAlmostEqual(brake["obligations_m"], base["obligations_m"] - 100)

    def test_limited_credit_then_buffer_then_arrears_and_settlement(self):
        previous = s.OPENING | {"bank_cash_m": 100, "contingency_m": 40, "arrears_m": 18}
        stress = s.finance(self.row, previous, self.plan)
        self.assertAlmostEqual(stress["delayed_m"], 360)
        self.assertAlmostEqual(stress["arrears_m"], 378)
        self.assertAlmostEqual(stress["gross_borrowing_m"], stress["principal_m"] + 100)
        self.assertEqual(stress["contingency_m"], 0)
        self.assertEqual(stress["bank_cash_m"], 0)
        restored = s.finance(self.row | {"bank_funding_m": 1500}, stress, self.plan)
        self.assertAlmostEqual(restored["arrears_paid_m"], 378)
        self.assertEqual(restored["arrears_m"], 0)
        self.assertGreater(restored["interest_m"], stress["interest_m"])
        with self.assertRaisesRegex(ValueError, "bank capacity"):
            s.finance(self.row | {"new_credit_m": 1000}, stress, self.plan)

    def test_payment_of_old_services_cannot_count_as_fresh_orders(self):
        previous = {"service_arrears_m": 80}
        funded = {"arrears_m": 25, "arrears_paid_m": 70}
        settled = s.service_delivery(self.plan | {"service_gap_m": 0}, funded, previous, 0.16)
        self.assertEqual(settled["old_services_settled_m"], 70)
        self.assertEqual(settled["service_arrears_m"], 10)
        self.assertEqual(settled["extra_paid_m"], 100)
        self.assertEqual(settled["service_fx_change_m"], 16 - 45)
        with self.assertRaisesRegex(ValueError, "total arrears"):
            s.service_delivery(
                self.plan | {"service_gap_m": 110},
                {"arrears_m": 189, "arrears_paid_m": 0},
                previous,
                0.16,
            )


class Postings(unittest.TestCase):
    def setUp(self):
        # No net deficit. Debt principal rolls over. Baghdad is inside the two ministry lines.
        self.annual = {"rail": 1200, "city": 1260}
        self.payments = []
        unit = 1e6 / 1300 / 12
        row = self.row = s.orders(RULE, s.PEOPLE * 1.2, 100, 8250, 0, 0)
        row.update(
            salary_m=60.8 * unit,
            pensions_m=17.8 * unit,
            transfers_m=27.5 * unit,
            maintenance_m=400,
            services_m=row["service_paid_m"] - 405,
            kri_own_m=50,
            revenue_m=155.4 * unit,
            oil_m=8250,
            protection_m=1,
            legacy_m=1000 / 12 - 1,
        )
        for k in (
            "capital",
            "overlap",
            "training",
            "contract",
            "contract_paid",
            "contract_held",
            "new_credit",
            "repaid_credit",
            "bank_funding",
            "bank_loss",
        ):
            row[k + "_m"] = 0
        row.update(s.finance(row, s.OPENING, row))

        def post(item, value=0, source="central", to="firms"):
            self.payments.append({"item": item, "payer": source, "recipient": to, "usd_m": value})

        for item in ("salary", "pensions", "transfers", "protection"):
            post(item, row[item + "_m"], to="households")
        for item in ("maintenance", "capital", "legacy", "overlap", "training"):
            post(item, row[item + "_m"])
        post("expense rounding", 0.1 * unit)
        post("Baghdad service", 5)
        post("rail capital", 100)
        post("other existing capital", row["ordinary_base_m"] - row["cancelled_m"])
        post("prior arrears")
        post("paid service contracts")
        post("contract hold", to="supplier escrow")
        post("delayed settlement", source="supplier escrow")
        post("KRI own income", 50, "firms", "KRI")
        for region, amount, local in (("KRI", 110, 50), ("governorates", row["services_m"] - 110, 0)):
            post(region + " transfer", amount, to=region)
            post(region + " essential services", amount + local, source=region)
        for name, amount in (
            ("oil receipts", 8250),
            ("tax", row["revenue_m"] - 8250),
            ("non-tax", 0),
            ("revenue rounding", 0),
        ):
            post(name, amount, "firms", "central")
        post("interest", row["interest_m"], to="banks")
        post("principal", row["principal_m"], to="banks")
        post("refinancing and draw", row["principal_m"], "banks", "central")
        post("contingency draw", source="contingency", to="central")
        post("term funding", source="depositors", to="banks")
        post("loss provision", source="banks", to="loss reserve")
        post("new credit", source="banks")
        post("credit repayment", source="firms", to="banks")

    def test_payment_changes_and_duplicate_charges_fail(self):
        def verify(payments):
            s.check_payments(self.row, payments, self.annual, s.OPENING, "2028-01")

        verify(self.payments)
        for item in (
            "rail capital",
            "Baghdad service",
            "maintenance",
            "other existing capital",
            "KRI essential services",
            "salary",
            "protection",
            "principal",
            "prior arrears",
        ):
            with self.subTest(item=item), self.assertRaises(ValueError):
                verify(
                    [p | {"usd_m": p["usd_m"] + 1} if p["item"] == item else p for p in self.payments]
                )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            verify(self.payments + [self.payments[0]])
        with self.assertRaisesRegex(ValueError, "central payments"):
            verify(self.payments + [self.payments[0] | {"item": "extra services"}])
